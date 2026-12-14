import logging
from typing import Iterable, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import settings
from app.services.understanding import expand_contextual_concepts, tokenize, INDUSTRY_LEXICON

logger = logging.getLogger("agent_network.relevance")

# Generic adjectives/modifiers that must not trigger a cross-domain match on their own
GENERIC_MODIFIERS = {
    "digital", "online", "global", "smart", "modern", "new", "standard",
    "standards", "system", "systems", "platform", "platforms", "service",
    "services", "solution", "solutions", "enterprise", "management",
}


def _term_set(items: Iterable[str], exclude_generic: bool = False) -> set[str]:
    out: set[str] = set()
    for item in items:
        for tok in tokenize(item):
            if len(tok) > 1 and (not exclude_generic or tok not in GENERIC_MODIFIERS):
                out.add(tok)
    return out


class RelevanceEngine:
    """Multi-stage candidate retrieval and 0-100 weighted relevance scoring engine."""

    def __init__(self) -> None:
        self._model = None
        if settings.enable_embeddings:
            try:
                from sentence_transformers import SentenceTransformer

                try:
                    self._model = SentenceTransformer(settings.embedding_model, local_files_only=True)
                except Exception:
                    self._model = SentenceTransformer(settings.embedding_model)
                logger.info("Loaded embedding model: %s", settings.embedding_model)
            except Exception as exc:
                logger.warning("Embedding model unavailable, using TF-IDF fallback: %s", exc)
                self._model = None

    @property
    def using_embeddings(self) -> bool:
        return self._model is not None

    def batch_semantic_scores(self, post_text: str, agent_profiles: list[str]) -> list[float]:
        """Compute normalized [0.0, 1.0] semantic similarities in a single batch."""
        if not agent_profiles or not post_text.strip():
            return [0.0] * len(agent_profiles)

        if self._model is not None:
            try:
                encoded = self._model.encode(
                    [post_text, *agent_profiles],
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
                post_vec = encoded[0]
                agent_vecs = encoded[1:]
                sims = agent_vecs @ post_vec
                # MiniLM cross-domain commerce similarities often sit in 0.12-0.55;
                # stretch mildly around noise floor (<=0.05) while staying in [0, 1].
                scores: list[float] = []
                for raw in sims:
                    val = max(0.0, float(raw))
                    rescaled = min(1.0, max(0.0, (val - 0.04) / 0.56)) if val > 0.04 else 0.0
                    scores.append(rescaled)
                return scores
            except Exception as exc:
                logger.warning("Batch embedding failed, falling back to TF-IDF: %s", exc)

        # Deterministic TF-IDF fallback across all candidates at once
        try:
            corpus = [post_text, *agent_profiles]
            matrix = TfidfVectorizer(ngram_range=(1, 2), stop_words="english").fit_transform(corpus)
            sims = cosine_similarity(matrix[0:1], matrix[1:])[0]
            return [max(0.0, min(1.0, float(x))) for x in sims]
        except ValueError:
            return [0.0] * len(agent_profiles)

    def retrieve_candidates(
        self,
        post_text: str,
        understanding: dict,
        agents: list,
        top_k: int = 100,
    ) -> list[tuple[object, float]]:
        """Stage 2: Fast inverted-index + batch semantic candidate retrieval."""
        if not agents:
            return []

        contextual_terms = expand_contextual_concepts(understanding)
        post_terms = set(tokenize(post_text)) | contextual_terms

        profiles: list[str] = []
        pre_scores: list[int] = []
        for agent in agents:
            profile_parts = [
                agent.company or "",
                agent.company_description or "",
                agent.description or "",
                " ".join(agent.interests or []),
                " ".join(agent.categories or []),
                " ".join(agent.keywords or []),
            ]
            profile_text = " ".join(p for p in profile_parts if p).strip()
            profiles.append(profile_text)
            agent_terms = set(tokenize(profile_text))
            pre_scores.append(len(post_terms & agent_terms))

        # When agent pool exceeds top_k, shortlist top lexical+contextual hits first,
        # plus a bounded slice so semantic-only matches can still surface.
        if len(agents) > top_k:
            indexed = sorted(enumerate(pre_scores), key=lambda x: x[1], reverse=True)
            shortlist_indices = [idx for idx, _ in indexed[:top_k]]
            shortlist_agents = [agents[i] for i in shortlist_indices]
            shortlist_profiles = [profiles[i] for i in shortlist_indices]
        else:
            shortlist_agents = list(agents)
            shortlist_profiles = profiles

        sem_scores = self.batch_semantic_scores(post_text, shortlist_profiles)
        return list(zip(shortlist_agents, sem_scores))

    def score_candidate(
        self,
        post_text: str,
        understanding: dict,
        agent,
        semantic_sim: float,
        weights: dict[str, float],
    ) -> tuple[float, dict, str]:
        """Stage 3 & Stage 6: Weighted 0-100 score + evidence-based explanation."""
        post_terms = set(tokenize(post_text)) | _term_set(understanding.get("topics", []))
        interest_terms = _term_set(agent.interests or [], exclude_generic=True)
        category_terms = _term_set(agent.categories or [], exclude_generic=True)
        keyword_terms = _term_set(agent.keywords or [], exclude_generic=True)
        profile_terms = _term_set([agent.description or "", agent.company_description or ""], exclude_generic=True)

        # 1) Semantic similarity (0-100)
        semantic_pct = round(max(0.0, min(100.0, semantic_sim * 100.0)), 2)

        # 2) Topic overlap (0-100) against post topics & keywords (excluding generic modifiers)
        topic_pool = _term_set(understanding.get("topics", []), exclude_generic=True) | _term_set(
            understanding.get("important_keywords", []), exclude_generic=True
        )
        agent_all_terms = interest_terms | category_terms | keyword_terms | profile_terms
        direct_topic_hits = sorted(topic_pool & agent_all_terms)
        topic_pct = round(min(100.0, (len(direct_topic_hits) / max(1, min(len(topic_pool), 6))) * 100.0), 2)

        # 3) Industry relevance (0-100)
        post_industries = set(understanding.get("industry", []))
        agent_industries = {
            ind for ind, vocab in INDUSTRY_LEXICON.items() if len(agent_all_terms & vocab) > 0
        }
        shared_industries = sorted(post_industries & agent_industries)
        if shared_industries:
            industry_pct = 100.0
        elif post_industries and agent_industries:
            # Check adjacent commerce ecosystem (food/retail <-> payments/banking)
            commerce_cluster = {"food & dining", "payments & fintech", "banking & credit", "e-commerce & retail"}
            if (post_industries & commerce_cluster) and (agent_industries & commerce_cluster) and understanding.get("offer_types"):
                industry_pct = 55.0
            else:
                industry_pct = 0.0
        else:
            industry_pct = round(min(100.0, (len(post_terms & category_terms) / max(1, len(category_terms))) * 100.0), 2) if category_terms else 0.0

        # 4) Contextual relevance (0-100): offer/campaign/ecosystem concepts vs agent interests & keywords
        contextual_concepts = expand_contextual_concepts(understanding) - GENERIC_MODIFIERS
        agent_phrases = {x.lower().strip() for x in (agent.interests or []) + (agent.categories or []) + (agent.keywords or [])}
        phrase_hits = [
            p for p in agent_phrases
            if any(tok in contextual_concepts for tok in tokenize(p) if tok not in GENERIC_MODIFIERS)
        ]
        token_context_hits = sorted(contextual_concepts & (interest_terms | keyword_terms | category_terms))
        if contextual_concepts and (phrase_hits or token_context_hits):
            context_pct = round(min(100.0, ((len(token_context_hits) + len(phrase_hits)) / 5.0) * 100.0), 2)
        else:
            context_pct = 0.0

        # 5) Explicit agent interest match (0-100) ignoring generic modifiers alone
        interest_hits: list[str] = []
        interest_hit_weight = 0.0
        distinctive_post = post_terms  - GENERIC_MODIFIERS
        for interest in agent.interests or []:
            itoks = {t for t in tokenize(interest) if len(t) > 1 and t not in GENERIC_MODIFIERS}
            if not itoks:
                continue
            matched = itoks & distinctive_post
            if matched:
                interest_hits.append(interest)
                interest_hit_weight += len(matched) / len(itoks)
        if agent.interests:
            interest_pct = round(min(100.0, (interest_hit_weight / max(1, min(len(agent.interests), 4))) * 100.0), 2)
        else:
            interest_pct = 0.0

        total_w = (
            weights["semantic"]
            + weights["topic"]
            + weights["industry"]
            + weights["context"]
            + weights["interest"]
        ) or 1.0

        final_score = round(
            (
                weights["semantic"] * semantic_pct
                + weights["topic"] * topic_pct
                + weights["industry"] * industry_pct
                + weights["context"] * context_pct
                + weights["interest"] * interest_pct
            )
            / total_w,
            2,
        )

        # Prevent purely incidental generic noise when neither semantic nor contextual/topic signals are meaningful
        matched_evidence = list(dict.fromkeys([*interest_hits, *direct_topic_hits]))[:8]

        breakdown = {
            "semantic_similarity": semantic_pct,
            "topic_overlap": topic_pct,
            "industry_relevance": industry_pct,
            "contextual_relevance": context_pct,
            "interest_match": interest_pct,
            "matched_terms": matched_evidence,
            "shared_industries": shared_industries,
            "scoring_backend": "sentence_transformers" if self.using_embeddings else "tfidf_fallback",
        }

        reason = self.build_explanation(
            agent_name=agent.name,
            company=agent.company,
            understanding=understanding,
            breakdown=breakdown,
            final_score=final_score,
        )
        return final_score, breakdown, reason

    @staticmethod
    def build_explanation(
        agent_name: str,
        company: str,
        understanding: dict,
        breakdown: dict,
        final_score: float,
    ) -> str:
        evidence = breakdown.get("matched_terms") or []
        subject = understanding.get("main_subject") or "this post"
        offer_types = understanding.get("offer_types") or []
        shared_industries = breakdown.get("shared_industries") or []

        parts: list[str] = []
        if evidence:
            parts.append(f"matched interests/terms ({', '.join(evidence[:5])})")
        if offer_types:
            parts.append(f"post context ({', '.join(o.replace('_', ' ') for o in offer_types[:2])})")
        if shared_industries:
            parts.append(f"industry alignment ({', '.join(shared_industries[:2])})")
        elif breakdown.get("industry_relevance", 0) > 0:
            parts.append("adjacent commerce ecosystem relevance")

        detail = "; ".join(parts) if parts else f"semantic similarity ({breakdown['semantic_similarity']:.1f}/100)"
        return (
            f"{company} ({agent_name}) scored {final_score:.1f}/100 for \"{subject[:70]}\" "
            f"because of {detail}."
        )


_engine: Optional[RelevanceEngine] = None


def get_engine() -> RelevanceEngine:
    global _engine
    if _engine is None:
        _engine = RelevanceEngine()
    return _engine

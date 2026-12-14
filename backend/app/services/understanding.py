import json
import logging
import re
from collections import Counter
from typing import Any

from app.config import settings

logger = logging.getLogger("agent_network.understanding")

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "during", "for", "from",
    "get", "has", "have", "in", "is", "it", "its", "of", "on", "or", "our", "out",
    "the", "their", "this", "to", "we", "will", "with", "you", "your", "all", "new",
    "now", "more", "about", "into", "over", "under", "than", "that", "these", "those",
}

# Generic domain lexicons (strictly domain/industry concepts, never company names)
INDUSTRY_LEXICON: dict[str, set[str]] = {
    "food & dining": {"food", "delivery", "restaurant", "restaurants", "meal", "meals", "dining", "grocery", "kitchen", "catering"},
    "payments & fintech": {"payment", "payments", "upi", "wallet", "cashback", "checkout", "transaction", "transactions", "merchant", "fintech"},
    "banking & credit": {"bank", "banking", "credit", "debit", "card", "cards", "loan", "emi", "rewards", "finance"},
    "e-commerce & retail": {"ecommerce", "e-commerce", "shopping", "retail", "store", "order", "orders", "marketplace", "delivery", "sale"},
    "automotive & mobility": {"vehicle", "vehicles", "car", "cars", "motorcycle", "motorcycles", "scooter", "scooters", "ev", "mobility", "charging", "automotive", "battery"},
    "cloud & software": {"cloud", "kubernetes", "devops", "software", "saas", "api", "microservice", "microservices", "infrastructure", "ai", "ml", "compute"},
    "healthcare & wellness": {"health", "healthcare", "medical", "pharmacy", "wellness", "clinic", "hospital", "diagnostics"},
    "logistics & supply chain": {"logistics", "freight", "shipping", "supply", "warehouse", "fleet", "courier", "dispatch"},
}

OFFER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("percentage_discount", re.compile(r"\b\d{1,3}\s*%\s*(off|discount|cashback|save)\b", re.IGNORECASE)),
    ("cashback_reward", re.compile(r"\b(cashback|reward|rewards|points|voucher|coupon)\b", re.IGNORECASE)),
    ("promotional_discount", re.compile(r"\b(offer|offers|deal|deals|discount|sale|promo|promotion|promotions)\b", re.IGNORECASE)),
    ("seasonal_campaign", re.compile(r"\b(diwali|festive|festival|holiday|new year|black friday|seasonal)\b", re.IGNORECASE)),
    ("product_launch", re.compile(r"\b(launch|launching|unveil|introducing|release|rollout|new feature)\b", re.IGNORECASE)),
    ("partnership_update", re.compile(r"\b(partnership|collaboration|integration|alliance|co-branded)\b", re.IGNORECASE)),
    ("market_advisory", re.compile(r"\b(advisory|alert|update|regulation|compliance|benchmark|report)\b", re.IGNORECASE)),
]

# General commerce/ecosystem bridges for contextual relevance (domain-level, zero company names)
CONTEXT_BRIDGES: dict[str, set[str]] = {
    "promotional_discount": {"offers", "discounts", "promotions", "cashback", "payment offers", "card offers", "merchant offers", "checkout", "retail"},
    "percentage_discount": {"discounts", "offers", "promotions", "cashback", "card offers", "payment offers", "shopping"},
    "cashback_reward": {"cashback", "payments", "upi", "credit cards", "card offers", "rewards", "banking"},
    "seasonal_campaign": {"festive", "offers", "promotions", "retail", "shopping", "merchant offers", "card offers"},
    "product_launch": {"launch", "product", "innovation", "release"},
    "market_advisory": {"market", "compliance", "industry", "update"},
}


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9%₹]+", (text or "").lower())


def clean_keywords(text: str) -> list[str]:
    tokens = [t for t in tokenize(text) if len(t) > 1 and t not in STOP_WORDS]
    counts = Counter(tokens)
    return [word for word, _ in counts.most_common(18)]


def extract_entities(text: str) -> list[str]:
    # Capitalized words/acronyms not just sentence-initial lowercase fillers
    candidates = re.findall(r"\b(?:[A-Z]{2,}|[A-Z][a-zA-Z0-9&-]{2,})\b", text or "")
    seen: list[str] = []
    for c in candidates:
        if c.lower() not in STOP_WORDS and c not in seen:
            seen.append(c)
    return seen[:12]


def _extract_deterministic(title: str, content: str, category: str, tags: list[str]) -> dict[str, Any]:
    combined = f"{title}. {content}".strip()
    lower_tokens = set(tokenize(f"{combined} {category} {' '.join(tags)}"))

    offer_types = [name for name, pat in OFFER_PATTERNS if pat.search(combined)]
    industries = [
        ind
        for ind, vocab in INDUSTRY_LEXICON.items()
        if len(lower_tokens & vocab) > 0
    ]
    if not industries and category and category.lower() != "general":
        industries = [category.lower()]

    services: list[str] = []
    service_phrases = [
        "food delivery", "digital payments", "credit cards", "card offers",
        "merchant offers", "online shopping", "ev charging", "cloud hosting",
        "supply chain", "fleet management", "instant delivery", "upi payments",
    ]
    lower_text = f"{combined} {category} {' '.join(tags)}".lower()
    for phrase in service_phrases:
        if phrase in lower_text:
            services.append(phrase)

    products: list[str] = []
    for kw in ["meals", "deliveries", "credit card", "debit card", "wallet", "upi", "scooters", "motorcycles", "battery", "api", "platform"]:
        if kw in lower_text:
            products.append(kw)

    keywords = clean_keywords(f"{title} {content} {' '.join(tags)}")
    topics = list(dict.fromkeys(
        [t.strip().lower() for t in tags if t.strip()]
        + ([category.strip().lower()] if category and category.strip().lower() != "general" else [])
        + services
        + keywords[:6]
    ))

    if offer_types:
        context = f"promotional commerce activity ({', '.join(offer_types)})"
    elif industries:
        context = f"industry update in {', '.join(industries[:2])}"
    else:
        context = "general business announcement"

    return {
        "main_subject": title.strip() or combined[:120],
        "topics": topics[:15],
        "entities": extract_entities(f"{title} {content}"),
        "products": products[:10],
        "services": services[:10],
        "offer_types": offer_types,
        "industry": industries,
        "context": context,
        "important_keywords": keywords[:15],
        "extractor": "deterministic_nlp",
    }


def understand_post(title: str, content: str, category: str = "general", tags: list[str] | None = None) -> dict[str, Any]:
    tags = tags or []
    base = _extract_deterministic(title, content, category, tags)

    if settings.use_llm_understanding and settings.gemini_api_key:
        try:
            import google.generativeai as genai

            genai.configure(api_key=settings.gemini_api_key)
            model = genai.GenerativeModel(settings.gemini_model)
            prompt = (
                "Extract structured JSON from this business post. Return ONLY valid JSON with keys: "
                "main_subject (string), topics (list[str]), entities (list[str]), products (list[str]), "
                "services (list[str]), offer_types (list[str]), industry (list[str]), context (string), "
                "important_keywords (list[str]).\n"
                f"Title: {title}\nCategory: {category}\nTags: {', '.join(tags)}\nContent: {content}"
            )
            res = model.generate_content(prompt)
            raw = (res.text or "").strip()
            raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("main_subject"):
                for key in ["topics", "entities", "products", "services", "offer_types", "industry", "important_keywords"]:
                    if isinstance(parsed.get(key), list):
                        base[key] = [str(x)[:80] for x in parsed[key][:15] if str(x).strip()]
                base["main_subject"] = str(parsed["main_subject"])[:200]
                if parsed.get("context"):
                    base["context"] = str(parsed["context"])[:300]
                base["extractor"] = "gemini"
        except Exception as exc:
            logger.warning("Gemini post understanding unavailable, using deterministic NLP: %s", exc)

    return base


def expand_contextual_concepts(understanding: dict[str, Any]) -> set[str]:
    """Derive generic ecosystem terms implied by offer types and industry context."""
    concepts: set[str] = set()
    for offer_type in understanding.get("offer_types", []):
        concepts |= CONTEXT_BRIDGES.get(offer_type, set())
    for topic in understanding.get("topics", []):
        concepts |= set(tokenize(topic))
    for kw in understanding.get("important_keywords", []):
        concepts |= set(tokenize(kw))
    for ind in understanding.get("industry", []):
        concepts |= INDUSTRY_LEXICON.get(ind, set())
    return concepts

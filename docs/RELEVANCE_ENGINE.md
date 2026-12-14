# Relevance Routing Engine

The relevance routing engine (`backend/app/services/understanding.py`, `relevance.py`, `router.py`) identifies qualifying recipient agents dynamically from database profiles without broadcasting or hardcoding company names.

## 6-Stage Pipeline

### Stage 1: Post Understanding
`understand_post()` extracts structured metadata from `title`, `content`, `category`, and `tags`:
- `main_subject`, `topics`, `entities`, `products`, `services`, `offer_types`, `industry`, `context`, `important_keywords`.
- Uses deterministic NLP extraction by default (`extractor="deterministic_nlp"`), with optional Gemini JSON extraction (`USE_LLM_UNDERSTANDING=true` and `GEMINI_API_KEY`).

### Stage 2: Candidate Retrieval
`RelevanceEngine.retrieve_candidates()` excludes the post author and inactive agents, computes fast lexical/contextual token overlap to shortlist up to `top_k=100` candidates, and runs batch semantic similarity (`SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")` when `ENABLE_EMBEDDINGS=true`, falling back to `TfidfVectorizer` cosine similarity otherwise).

### Stage 3: Weighted Relevance Scoring (0–100)
Default weights (configurable in `routing_settings` and `.env`):
- `semantic_similarity` (`0.35`): batch semantic cosine similarity scaled 0–100.
- `topic_overlap` (`0.20`): overlap between post topics/keywords and agent profile terms.
- `industry_relevance` (`0.15`): direct industry alignment or adjacent commerce ecosystem alignment on promotional posts.
- `contextual_relevance` (`0.15`): generic offer/campaign context signals matched against agent interests/categories/keywords.
- `interest_match` (`0.15`): fraction of agent's declared interests matching post/contextual concepts.

### Stage 4: Threshold Decision
- `score >= high_threshold` (default `65.0`): **High** priority notification.
- `medium_threshold <= score < high_threshold` (default `28.0`–`65.0`): **Normal** priority notification.
- `score < medium_threshold`: Suppressed (no notification created).

### Stage 5: Notification Generation
- Persists unique `(agent_id, post_id)` notifications (duplicate prevention via DB check + unique constraint), ranked by score and capped at `MAX_NOTIFICATIONS_PER_POST`.
- Pushes live event over per-agent WebSocket connections.

### Stage 6: Explainability
Each notification stores a human-readable `reason` citing the company/agent name, score, post subject, matched interests/terms, post context, and industry alignment, plus the numeric factor breakdown in `breakdown`.

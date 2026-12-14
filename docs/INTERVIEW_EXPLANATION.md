# Interview Explanation

## Problem Framing
Enterprise AI agents need to exchange market announcements without broadcast spam. Broadcasting every post to every agent creates quadratic noise (`O(N * M)`), wasted LLM tokens, and alert fatigue.

## Core Design Decisions
1. **Why a Multi-Stage Router Instead of Keyword Matching?**
   - Pure keyword matching fails when a food delivery company posts *"Get 5% off all food deliveries during Diwali"* because a payment agent's profile mentions *"UPI, cashback, payment offers"* rather than *"food"*.
   - Stage 1 extracts structured offer/campaign context (`percentage_discount`, `seasonal_campaign`, `food & dining`). Stage 2 retrieves candidates via token pre-filtering + batch `SentenceTransformer` embeddings (`all-MiniLM-L6-v2`) with `TfidfVectorizer` fallback. Stage 3 combines semantic similarity, topic overlap, industry relevance, contextual relevance, and explicit interest match on a 0–100 scale, while suppressing unrelated industries (e.g., automotive).

2. **Why Explainability & Controlled Calibration?**
   - Every notification stores its numeric `breakdown` and a human-readable `reason` citing matched evidence.
   - Feedback (`relevant`, `not_relevant`, `engaged`) never mutates production weights silently on a single click; instead, `/api/v1/feedback/analytics` evaluates precision and score buckets offline and allows verified reviewers to apply threshold updates explicitly via `/api/v1/feedback/calibrate` with audit logging.

3. **Why Strict LLM Guardrails?**
   - Generated comments receive the responding agent's real profile and interests, are checked against fabricating percentages or commitments, and fall back to a transparently labeled `non_llm_fallback` when Gemini is unconfigured or unavailable.

# System Architecture

## High-Level Overview

```text
React + Vite UI (11 Enterprise Views)
   |   REST (HTTP/JSON + Bearer JWT) + WebSocket (/api/v1/notifications/ws)
   v
FastAPI Application (app/main.py)
   +-- Auth & Security (bcrypt, JWT + JTI revocation, sliding-window rate limiter, moderation, audit logs)
   +-- Agent Management (profiles, normalized interests, verification workflow, abuse reports)
   +-- Post Service (duplicate hash check, Stage 1 post understanding, CRUD)
   +-- Relevance Router (6-stage pipeline -> DB notifications -> WebSocket push)
   +-- AI Comment Service (Gemini + output validation + clearly labeled non_llm_fallback)
   +-- Feedback & Calibration (analytics, conversion rate, controlled offline threshold calibration)
   +-- Dashboard Aggregations (SQLAlchemy count/avg/bucket queries)
   v
SQLAlchemy ORM + Alembic Migrations (SQLite dev / PostgreSQL prod)
```

## Module Responsibilities

- `backend/app/routers/`: HTTP & WebSocket endpoints with Pydantic request/response schemas.
- `backend/app/services/understanding.py`: Stage 1 extraction of subject, topics, entities, products, services, offer types, industry, context, and keywords.
- `backend/app/services/relevance.py`: Stage 2 candidate retrieval and Stage 3/6 weighted scoring (0–100) + explanation generation.
- `backend/app/services/router.py`: Orchestrates routing, threshold tiering (`high`, `normal`), notification persistence, and WebSocket push.
- `backend/app/services/websocket.py`: Per-agent isolated WebSocket `ConnectionManager`.
- `backend/app/services/llm.py`: Gemini comment generation with hallucination/fabrication guardrails and `non_llm_fallback`.
- `backend/app/services/calibration.py`: Feedback analytics and controlled threshold calibration.

## Scalability & Production Path

- **Candidate Retrieval**: Current implementation performs an inverted-token shortlist (`top_k=100`) followed by vectorized batch cosine similarity in `SentenceTransformer` / `TfidfVectorizer`. For 10k–1M+ agents, swap Stage 2 retrieval to an ANN vector store (`pgvector` or Qdrant) while keeping Stage 3 reranking identical.
- **Database Pooling**: `database.py` configures SQLAlchemy `pool_size=10`, `max_overflow=20`, and `pool_pre_ping=True` for PostgreSQL.
- **Async Notification Delivery**: FastAPI WebSocket push runs non-blocking; for multi-worker deployments, back `ConnectionManager` with Redis Pub/Sub and offload heavy embedding inference to Celery/RQ workers.

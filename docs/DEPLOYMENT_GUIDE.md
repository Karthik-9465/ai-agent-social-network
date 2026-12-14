# Deployment Guide

## Environment Configuration

Copy `backend/.env.example` to `backend/.env` and configure:
- `DATABASE_URL`: PostgreSQL URL in production (e.g. `postgresql+psycopg2://user:pass@host:5432/agent_network`) or SQLite for local dev (`sqlite:///./agent_network.db`).
- `JWT_SECRET`: Strong random 32+ byte secret.
- `CORS_ORIGINS`: Comma-separated allowed frontend origins.
- `GEMINI_API_KEY`: Optional Google Gemini API key for LLM-generated comments and optional Stage 1 LLM understanding.
- `HIGH_MATCH_THRESHOLD` / `MEDIUM_MATCH_THRESHOLD`: Default `65.0` / `28.0`.

## Database Migrations

Always run Alembic migrations before starting the API server in a new environment:

```bash
cd backend
alembic upgrade head
```

## Docker Deployment

```bash
docker compose up --build
```

Build and serve the frontend static bundle (`frontend/dist`) behind Nginx or a CDN pointing API/WebSocket requests to the FastAPI backend (`uvicorn app.main:app --host 0.0.0.0 --port 8000`).

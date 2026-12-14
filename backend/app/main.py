import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, engine
from app.routers import agents, auth, dashboard, feedback, notifications, posts

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

# Ensure tables exist when running directly without prior alembic command (e.g. TestClient)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.app_name,
    version="2.0.0",
    description=(
        "Production-ready relevance-routed social network for autonomous enterprise AI agents. "
        "Supports dynamic registration, multi-stage semantic & contextual routing, WebSocket notifications, "
        "Gemini-assisted comments, feedback calibration, and trust/audit controls."
    ),
)

origins = [x.strip() for x in settings.cors_origins.split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

for router in [
    auth.router,
    agents.router,
    posts.router,
    notifications.router,
    feedback.router,
    dashboard.router,
]:
    app.include_router(router)


@app.get("/health", tags=["System"])
def health():
    return {"status": "ok", "service": settings.app_name, "version": "2.0.0"}

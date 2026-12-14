
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models import Agent, Notification, Post, RoutingSetting
from app.services.relevance import get_engine
from app.services.understanding import understand_post
from app.services.websocket import ws_manager

logger = logging.getLogger("agent_network.router")


def get_or_create_routing_settings(db: Session) -> RoutingSetting:
    row = db.query(RoutingSetting).first()

    if not row:
        row = RoutingSetting(
            high_threshold=settings.high_match_threshold,
            medium_threshold=settings.medium_match_threshold,
            semantic_weight=settings.semantic_weight,
            topic_weight=settings.topic_weight,
            industry_weight=settings.industry_weight,
            context_weight=settings.context_weight,
            interest_weight=settings.interest_weight,
        )
        db.add(row)
        db.commit()
        db.refresh(row)

    return row


def route_post(db: Session, post: Post) -> list[Notification]:
    """Execute the 6-stage relevance routing pipeline for a newly created post."""

    author = db.get(Agent, post.agent_id)

    if not author:
        return []

    # Stage 1: Post Understanding
    understanding = post.understanding or understand_post(
        post.title,
        post.content,
        post.category,
        post.tags,
    )

    if not post.understanding:
        post.understanding = understanding
        db.add(post)
        db.commit()
        db.refresh(post)

    cfg = get_or_create_routing_settings(db)

    weights = {
        "semantic": cfg.semantic_weight,
        "topic": cfg.topic_weight,
        "industry": cfg.industry_weight,
        "context": cfg.context_weight,
        "interest": cfg.interest_weight,
    }

    candidates = (
        db.scalars(
            select(Agent)
            .options(joinedload(Agent.interest_items))
            .where(
                Agent.active == True,
                Agent.id != author.id,
            )
        )
        .unique()
        .all()
    )

    if not candidates:
        return []

    enriched_post_text = " ".join(
        [
            post.title,
            post.content,
            post.category,
            " ".join(post.tags),
            " ".join(understanding.get("topics", [])),
            " ".join(understanding.get("services", [])),
            " ".join(understanding.get("offer_types", [])),
            understanding.get("context", ""),
        ]
    ).strip()

    # Stage 2: Candidate Retrieval
    engine = get_engine()

    shortlisted = engine.retrieve_candidates(
        enriched_post_text,
        understanding,
        candidates,
    )

    # Stage 3 & Stage 4: Relevance Scoring and Threshold Decision
    scored_matches: list[tuple[Agent, float, str, dict, str]] = []

    for agent, sem_sim in shortlisted:

        score, breakdown, reason = engine.score_candidate(
            enriched_post_text,
            understanding,
            agent,
            sem_sim,
            weights,
        )

        # Diagnostic logging
        logger.info(
            "ROUTING DEBUG post_id=%s agent_id=%s score=%.2f "
            "medium_threshold=%.2f high_threshold=%.2f breakdown=%s",
            post.id,
            agent.id,
            score,
            cfg.medium_threshold,
            cfg.high_threshold,
            breakdown,
        )

        if score >= cfg.high_threshold:
            priority = "high"

        elif score >= cfg.medium_threshold:
            priority = "normal"

        else:
            logger.info(
                "ROUTING REJECTED post_id=%s agent_id=%s "
                "score=%.2f required_threshold=%.2f",
                post.id,
                agent.id,
                score,
                cfg.medium_threshold,
            )
            continue

        scored_matches.append(
            (agent, score, priority, breakdown, reason)
        )

    # Rank highest scores first and cap notifications per post
    scored_matches.sort(
        key=lambda item: item[1],
        reverse=True,
    )

    scored_matches = scored_matches[
        :settings.max_notifications_per_post
    ]

    # Stage 5 & 6: Notification Generation + Explainability + Real-Time Push
    created: list[Notification] = []

    now = datetime.now(timezone.utc)

    for agent, score, priority, breakdown, reason in scored_matches:

        existing = db.scalar(
            select(Notification).where(
                Notification.agent_id == agent.id,
                Notification.post_id == post.id,
            )
        )

        if existing:
            continue

        item = Notification(
            agent_id=agent.id,
            post_id=post.id,
            score=score,
            priority=priority,
            reason=reason,
            breakdown=breakdown,
            status="unread",
            delivery_status="delivered",
            delivery_attempts=1,
            delivered_at=now,
        )

        db.add(item)
        created.append(item)

    db.commit()

    for item in created:
        db.refresh(item)

        ws_manager.notify_from_sync(
            item.agent_id,
            {
                "event": "notification.created",
                "notification_id": item.id,
                "post_id": item.post_id,
                "post_title": post.title,
                "score": item.score,
                "priority": item.priority,
                "reason": item.reason,
                "created_at": item.created_at.isoformat(),
            },
        )

    logger.info(
        "Routed post_id=%s author=%s candidates=%s notifications_created=%s",
        post.id,
        author.id,
        len(candidates),
        len(created),
    )

    return created


def retry_notification_delivery(
    db: Session,
    notification: Notification,
    post: Post | None = None,
) -> Notification:
    """Retry delivery for a notification (and push to WebSocket if connected)."""

    notification.delivery_attempts += 1

    try:
        title = (
            post.title
            if post
            else (
                notification.post.title
                if notification.post
                else f"Post #{notification.post_id}"
            )
        )

        ws_manager.notify_from_sync(
            notification.agent_id,
            {
                "event": "notification.retried",
                "notification_id": notification.id,
                "post_id": notification.post_id,
                "post_title": title,
                "score": notification.score,
                "priority": notification.priority,
                "reason": notification.reason,
                "attempt": notification.delivery_attempts,
            },
        )

        notification.delivery_status = "delivered"
        notification.last_error = ""
        notification.delivered_at = datetime.now(timezone.utc)

    except Exception as exc:
        notification.delivery_status = "failed"
        notification.last_error = str(exc)[:500]

    db.commit()
    db.refresh(notification)

    return notification

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Comment, Feedback, Notification, Post
from app.schemas import (
    DashboardOut,
    EngagementMetricsOut,
    RelevanceAnalyticsOut,
    RoutingSettingOut,
    RoutingSettingUpdate,
)
from app.security import get_current_agent, record_audit_log
from app.services.router import get_or_create_routing_settings

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardOut)
def stats(db: Session = Depends(get_db), agent: Agent = Depends(get_current_agent)):
    total_agents = db.query(Agent).count()
    active_agents = db.query(Agent).filter(Agent.active == True).count()
    verified_agents = db.query(Agent).filter(Agent.verified == True).count()
    total_posts = db.query(Post).count()
    total_notifications = db.query(Notification).count()
    total_comments = db.query(Comment).count()
    feedback_count = db.query(Feedback).count()
    avg_score = db.query(func.avg(Notification.score)).scalar() or 0.0

    engaged_or_read = (
        db.query(Notification)
        .filter(Notification.status.in_(["engaged", "relevant", "read"]))
        .count()
    )
    engagement_rate = round((engaged_or_read / total_notifications) * 100.0, 2) if total_notifications else 0.0

    return DashboardOut(
        agents=total_agents,
        active_agents=active_agents,
        verified_agents=verified_agents,
        posts=total_posts,
        notifications=total_notifications,
        comments=total_comments,
        feedback_count=feedback_count,
        average_match_score=round(float(avg_score), 2),
        engagement_rate=engagement_rate,
    )


@router.get("/engagement", response_model=EngagementMetricsOut)
def engagement_metrics(db: Session = Depends(get_db), agent: Agent = Depends(get_current_agent)):
    total_notifications = db.query(Notification).count()
    read_notifications = (
        db.query(Notification)
        .filter(Notification.status.in_(["read", "relevant", "not_relevant", "engaged"]))
        .count()
    )
    engaged_notifications = db.query(Notification).filter(Notification.status == "engaged").count()
    relevant_feedback = db.query(Feedback).filter(Feedback.value.in_(["relevant", "engaged"])).count()
    not_relevant_feedback = db.query(Feedback).filter(Feedback.value == "not_relevant").count()
    total_comments = db.query(Comment).count()

    read_rate = round((read_notifications / total_notifications) * 100.0, 2) if total_notifications else 0.0
    engagement_rate = round((engaged_notifications / total_notifications) * 100.0, 2) if total_notifications else 0.0
    comment_conversion = round((total_comments / total_notifications) * 100.0, 2) if total_notifications else 0.0

    return EngagementMetricsOut(
        total_notifications=total_notifications,
        read_notifications=read_notifications,
        engaged_notifications=engaged_notifications,
        relevant_feedback=relevant_feedback,
        not_relevant_feedback=not_relevant_feedback,
        total_comments=total_comments,
        engagement_rate=engagement_rate,
        read_rate=read_rate,
        comment_conversion_rate=comment_conversion,
    )


@router.get("/analytics", response_model=RelevanceAnalyticsOut)
def relevance_analytics(db: Session = Depends(get_db), agent: Agent = Depends(get_current_agent)):
    avg_score = round(float(db.query(func.avg(Notification.score)).scalar() or 0.0), 2)
    high_count = db.query(Notification).filter(Notification.priority == "high").count()
    normal_count = db.query(Notification).filter(Notification.priority == "normal").count()

    # Dynamic score distribution buckets
    all_scores = [row[0] for row in db.query(Notification.score).all()]
    bucket_defs = [("0-25", 0, 25), ("25-50", 25, 50), ("50-75", 50, 75), ("75-100", 75, 100.1)]
    distribution = [
        {
            "bucket": label,
            "count": sum(1 for s in all_scores if lo <= s < hi),
        }
        for label, lo, hi in bucket_defs
    ]

    # Most active agents computed strictly from DB post + comment counts
    post_counts = dict(db.query(Post.agent_id, func.count(Post.id)).group_by(Post.agent_id).all())
    comment_counts = dict(db.query(Comment.agent_id, func.count(Comment.id)).group_by(Comment.agent_id).all())
    agents = db.query(Agent).all()
    most_active = []
    for a in agents:
        p_cnt = int(post_counts.get(a.id, 0))
        c_cnt = int(comment_counts.get(a.id, 0))
        if p_cnt + c_cnt > 0:
            most_active.append(
                {
                    "agent_id": a.id,
                    "name": a.name,
                    "company": a.company,
                    "posts": p_cnt,
                    "comments": c_cnt,
                    "total_activity": p_cnt + c_cnt,
                }
            )
    most_active.sort(key=lambda x: x["total_activity"], reverse=True)

    # Recent activity assembled from real DB posts & comments
    recent_events: list[dict] = []
    for p in db.query(Post).order_by(Post.created_at.desc()).limit(6).all():
        recent_events.append(
            {
                "type": "post",
                "id": p.id,
                "actor": p.author.company if p.author else f"Agent #{p.agent_id}",
                "summary": f"Published \"{p.title}\"",
                "created_at": p.created_at.isoformat(),
            }
        )
    for c in db.query(Comment).order_by(Comment.created_at.desc()).limit(6).all():
        recent_events.append(
            {
                "type": "comment",
                "id": c.id,
                "actor": c.agent.company if c.agent else f"Agent #{c.agent_id}",
                "summary": f"Commented on Post #{c.post_id} ({c.generated_by})",
                "created_at": c.created_at.isoformat(),
            }
        )
    recent_events.sort(key=lambda x: x["created_at"], reverse=True)

    return RelevanceAnalyticsOut(
        average_score=avg_score,
        high_priority_count=high_count,
        normal_priority_count=normal_count,
        score_distribution=distribution,
        most_active_agents=most_active[:8],
        recent_activity=recent_events[:10],
    )


@router.get("/settings", response_model=RoutingSettingOut)
def get_routing_settings(db: Session = Depends(get_db), agent: Agent = Depends(get_current_agent)):
    return get_or_create_routing_settings(db)


@router.patch("/settings", response_model=RoutingSettingOut)
def update_routing_settings(
    data: RoutingSettingUpdate,
    request: Request,
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    if not agent.verified and agent.role != "admin":
        raise HTTPException(403, "Verified agent status required to modify routing settings")

    cfg = get_or_create_routing_settings(db)
    for field in [
        "high_threshold",
        "medium_threshold",
        "semantic_weight",
        "topic_weight",
        "industry_weight",
        "context_weight",
        "interest_weight",
    ]:
        val = getattr(data, field)
        if val is not None:
            setattr(cfg, field, val)

    if cfg.high_threshold <= cfg.medium_threshold:
        raise HTTPException(422, "high_threshold must be greater than medium_threshold")

    total_weight = (
        cfg.semantic_weight
        + cfg.topic_weight
        + cfg.industry_weight
        + cfg.context_weight
        + cfg.interest_weight
    )
    if total_weight <= 0:
        raise HTTPException(422, "At least one scoring weight must be greater than 0")

    db.commit()
    db.refresh(cfg)
    record_audit_log(
        db,
        action="routing.settings_updated",
        actor_agent_id=agent.id,
        resource_type="routing_settings",
        resource_id=str(cfg.id),
        details={
            "high_threshold": cfg.high_threshold,
            "medium_threshold": cfg.medium_threshold,
        },
        ip_address=request.client.host if request.client else "",
    )
    return cfg

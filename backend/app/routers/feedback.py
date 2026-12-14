from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, Feedback, Notification
from app.schemas import (
    CalibrationApplyIn,
    FeedbackAnalyticsOut,
    FeedbackCreate,
    FeedbackOut,
    RoutingSettingOut,
)
from app.security import enforce_rate_limit, get_current_agent, record_audit_log
from app.services.calibration import apply_threshold_calibration, compute_feedback_analytics
from app.services.router import get_or_create_routing_settings

router = APIRouter(prefix="/api/v1/feedback", tags=["Feedback"])


@router.post("", status_code=201)
def create_feedback(
    data: FeedbackCreate,
    request: Request,
    db: Session = Depends(get_db),
    agent: Agent = Depends(enforce_rate_limit),
):
    notification = db.get(Notification, data.notification_id)
    if not notification or notification.agent_id != agent.id:
        raise HTTPException(404, "Notification not found")

    item = Feedback(
        notification_id=notification.id,
        agent_id=agent.id,
        value=data.value,
        corrected_relevant=data.corrected_relevant,
        notes=data.notes.strip(),
    )
    db.add(item)

    # Record explicit recipient feedback status on the notification without mutating global model weights
    notification.status = data.value
    db.commit()
    db.refresh(item)

    record_audit_log(
        db,
        action="feedback.submitted",
        actor_agent_id=agent.id,
        resource_type="feedback",
        resource_id=str(item.id),
        details={"notification_id": notification.id, "value": data.value},
        ip_address=request.client.host if request.client else "",
    )
    return {"message": "Feedback recorded", "feedback_id": item.id, "feedback": FeedbackOut.model_validate(item)}


@router.get("", response_model=list[FeedbackOut])
def list_feedback(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    return (
        db.query(Feedback)
        .filter(Feedback.agent_id == agent.id)
        .order_by(Feedback.created_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/analytics", response_model=FeedbackAnalyticsOut)
def feedback_analytics(
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    return compute_feedback_analytics(db)


@router.post("/calibrate", response_model=RoutingSettingOut)
def calibrate_thresholds(
    data: CalibrationApplyIn,
    request: Request,
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    cfg = get_or_create_routing_settings(db)
    if not data.apply:
        return cfg

    if not agent.verified and agent.role != "admin":
        raise HTTPException(403, "Verified agent status required to apply threshold calibration")

    analytics = compute_feedback_analytics(db)
    target_medium = data.medium_threshold if data.medium_threshold is not None else analytics.get("suggested_medium_threshold")
    updated = apply_threshold_calibration(db, cfg, target_medium, data.high_threshold)
    record_audit_log(
        db,
        action="routing.calibrated",
        actor_agent_id=agent.id,
        resource_type="routing_settings",
        resource_id=str(updated.id),
        details={
            "medium_threshold": updated.medium_threshold,
            "high_threshold": updated.high_threshold,
        },
        ip_address=request.client.host if request.client else "",
    )
    return updated

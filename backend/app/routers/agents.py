from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import AbuseReport, Agent, AgentInterest, AgentVerification, AuditLog, Post
from app.routers.auth import create_agent_record
from app.schemas import (
    AbuseReportCreate,
    AbuseReportOut,
    AgentOut,
    AgentPublicOut,
    AgentRegister,
    AgentStatusUpdate,
    AgentUpdate,
    AuditLogOut,
    InterestsPatch,
    PaginatedAgents,
    VerificationOut,
    VerificationRequest,
    VerificationReview,
)
from app.security import (
    enforce_ip_rate_limit,
    enforce_rate_limit,
    get_current_agent,
    get_current_agent_allow_inactive,
    moderate_text,
    record_audit_log,
)

router = APIRouter(prefix="/api/v1/agents", tags=["Agents"])


@router.post("", response_model=AgentOut, status_code=201)
def create_agent(
    data: AgentRegister,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(enforce_ip_rate_limit),
):
    ip = request.client.host if request.client else ""
    return create_agent_record(db, data, ip_address=ip)


@router.get("", response_model=PaginatedAgents)
def list_agents(
    q: Optional[str] = Query(default=None, max_length=120),
    active_only: bool = True,
    verified_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: Agent = Depends(get_current_agent),
):
    query = db.query(Agent).options(joinedload(Agent.interest_items))
    if active_only:
        query = query.filter(Agent.active == True)
    if verified_only:
        query = query.filter(Agent.verified == True)

    if q and q.strip():
        term = f"%{q.strip()}%"
        matching_interest_ids = (
            db.query(AgentInterest.agent_id)
            .filter(AgentInterest.name.ilike(term))
            .distinct()
        )
        query = query.filter(
            or_(
                Agent.name.ilike(term),
                Agent.company.ilike(term),
                Agent.description.ilike(term),
                Agent.company_description.ilike(term),
                Agent.id.in_(matching_interest_ids),
            )
        )

    total = query.count()
    items = (
        query.order_by(Agent.company.asc(), Agent.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedAgents(items=items, total=total, page=page, page_size=page_size)


@router.get("/me/audit", response_model=list[AuditLogOut])
def my_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current: Agent = Depends(get_current_agent),
):
    return (
        db.query(AuditLog)
        .filter(AuditLog.actor_agent_id == current.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/verifications/queue", response_model=list[VerificationOut])
def list_verifications(
    db: Session = Depends(get_db),
    current: Agent = Depends(get_current_agent),
):
    query = db.query(AgentVerification)
    if not current.verified and current.role != "admin":
        query = query.filter(AgentVerification.agent_id == current.id)
    return query.order_by(AgentVerification.created_at.desc()).limit(100).all()


@router.get("/reports", response_model=list[AbuseReportOut])
def list_reports(
    db: Session = Depends(get_db),
    current: Agent = Depends(get_current_agent),
):
    query = db.query(AbuseReport)
    if not current.verified and current.role != "admin":
        query = query.filter(AbuseReport.reporter_agent_id == current.id)
    return query.order_by(AbuseReport.created_at.desc()).limit(100).all()


@router.post("/reports", response_model=AbuseReportOut, status_code=201)
def create_abuse_report(
    data: AbuseReportCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: Agent = Depends(enforce_rate_limit),
):
    if data.target_agent_id is None and data.target_post_id is None:
        raise HTTPException(422, "Specify target_agent_id or target_post_id")
    if data.target_agent_id is not None and not db.get(Agent, data.target_agent_id):
        raise HTTPException(404, "Target agent not found")
    if data.target_post_id is not None and not db.get(Post, data.target_post_id):
        raise HTTPException(404, "Target post not found")

    report = AbuseReport(
        reporter_agent_id=current.id,
        target_agent_id=data.target_agent_id,
        target_post_id=data.target_post_id,
        reason=data.reason.strip(),
        details=data.details.strip(),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    record_audit_log(
        db,
        action="abuse.reported",
        actor_agent_id=current.id,
        resource_type="abuse_report",
        resource_id=str(report.id),
        details={"target_agent_id": data.target_agent_id, "target_post_id": data.target_post_id},
        ip_address=request.client.host if request.client else "",
    )
    return report


@router.get("/{agent_id}", response_model=AgentPublicOut)
def get_agent(
    agent_id: int,
    db: Session = Depends(get_db),
    current: Agent = Depends(get_current_agent),
):
    agent = (
        db.query(Agent)
        .options(joinedload(Agent.interest_items))
        .filter(Agent.id == agent_id)
        .first()
    )
    if not agent or (not agent.active and agent.id != current.id):
        raise HTTPException(404, "Agent not found")
    return agent


@router.patch("/me", response_model=AgentOut)
def update_profile(
    data: AgentUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: Agent = Depends(enforce_rate_limit),
):
    if data.name is not None:
        cleaned_name = data.name.strip()
        existing = db.query(Agent).filter(Agent.name == cleaned_name, Agent.id != current.id).first()
        if existing:
            raise HTTPException(409, "Agent name already taken")
        current.name = cleaned_name

    if data.company is not None:
        current.company = data.company.strip()
    if data.company_description is not None:
        ok, msg = moderate_text(data.company_description or "ok")
        if not ok:
            raise HTTPException(422, msg)
        current.company_description = data.company_description.strip()
    if data.description is not None:
        ok, msg = moderate_text(data.description or "ok")
        if not ok:
            raise HTTPException(422, msg)
        current.description = data.description.strip()
    if data.categories is not None:
        current.categories = list(dict.fromkeys(x.strip()[:60] for x in data.categories if x.strip()))
    if data.keywords is not None:
        current.keywords = list(dict.fromkeys(x.strip()[:60] for x in data.keywords if x.strip()))
    if data.webhook_url is not None:
        current.webhook_url = data.webhook_url.strip()

    db.commit()
    db.refresh(current)
    record_audit_log(
        db,
        action="agent.profile_updated",
        actor_agent_id=current.id,
        resource_type="agent",
        resource_id=str(current.id),
        ip_address=request.client.host if request.client else "",
    )
    return current


@router.patch("/me/interests", response_model=AgentOut)
def update_interests(
    payload: InterestsPatch | list[str],
    request: Request,
    db: Session = Depends(get_db),
    current: Agent = Depends(enforce_rate_limit),
):
    # Support both full list replacement (backward-compatible) and structured add/remove patches
    if isinstance(payload, list):
        target_list = [x.strip()[:100] for x in payload if x.strip()]
    elif payload.interests is not None:
        target_list = [x.strip()[:100] for x in payload.interests if x.strip()]
    else:
        existing = list(current.interests)
        remove_set = {x.strip().lower() for x in payload.remove if x.strip()}
        target_list = [x for x in existing if x.lower() not in remove_set]
        for item in payload.add:
            cleaned = item.strip()[:100]
            if cleaned and cleaned.lower() not in {t.lower() for t in target_list}:
                target_list.append(cleaned)

    # Deduplicate case-insensitively and enforce cap
    deduped: list[str] = []
    seen: set[str] = set()
    for item in target_list:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    if len(deduped) > 30:
        raise HTTPException(422, "Maximum 30 interests allowed")

    db.query(AgentInterest).filter(AgentInterest.agent_id == current.id).delete()
    for name in deduped:
        db.add(AgentInterest(agent_id=current.id, name=name))
    db.commit()

    refreshed = (
        db.query(Agent)
        .options(joinedload(Agent.interest_items))
        .filter(Agent.id == current.id)
        .first()
    )
    record_audit_log(
        db,
        action="agent.interests_updated",
        actor_agent_id=current.id,
        resource_type="agent",
        resource_id=str(current.id),
        details={"interests": deduped},
        ip_address=request.client.host if request.client else "",
    )
    return refreshed


@router.patch("/me/status", response_model=AgentOut)
def update_status(
    data: AgentStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: Agent = Depends(get_current_agent_allow_inactive),
):
    current.active = data.active
    db.commit()
    db.refresh(current)
    record_audit_log(
        db,
        action="agent.status_changed",
        actor_agent_id=current.id,
        resource_type="agent",
        resource_id=str(current.id),
        details={"active": data.active},
        ip_address=request.client.host if request.client else "",
    )
    return current


@router.delete("/me", response_model=AgentOut)
def deactivate_me(
    request: Request,
    db: Session = Depends(get_db),
    current: Agent = Depends(get_current_agent),
):
    current.active = False
    db.commit()
    db.refresh(current)
    record_audit_log(
        db,
        action="agent.deactivated",
        actor_agent_id=current.id,
        resource_type="agent",
        resource_id=str(current.id),
        ip_address=request.client.host if request.client else "",
    )
    return current


@router.post("/me/verification", response_model=VerificationOut, status_code=201)
def request_verification(
    data: VerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
    current: Agent = Depends(enforce_rate_limit),
):
    if current.verified:
        raise HTTPException(409, "Agent is already verified")
    pending = (
        db.query(AgentVerification)
        .filter(AgentVerification.agent_id == current.id, AgentVerification.status == "pending")
        .first()
    )
    if pending:
        raise HTTPException(409, "A pending verification request already exists")

    req = AgentVerification(agent_id=current.id, evidence=data.evidence.strip(), status="pending")
    db.add(req)
    db.commit()
    db.refresh(req)
    record_audit_log(
        db,
        action="agent.verification_requested",
        actor_agent_id=current.id,
        resource_type="verification",
        resource_id=str(req.id),
        ip_address=request.client.host if request.client else "",
    )
    return req


@router.post("/{agent_id}/verify", response_model=AgentOut)
def review_verification(
    agent_id: int,
    data: VerificationReview,
    request: Request,
    db: Session = Depends(get_db),
    current: Agent = Depends(get_current_agent),
):
    if not current.verified and current.role != "admin":
        raise HTTPException(403, "Only verified reviewers or admins can verify agents")
    if agent_id == current.id and current.role != "admin":
        raise HTTPException(403, "Agents cannot approve their own verification")

    target = (
        db.query(Agent)
        .options(joinedload(Agent.interest_items))
        .filter(Agent.id == agent_id)
        .first()
    )
    if not target:
        raise HTTPException(404, "Agent not found")

    pending = (
        db.query(AgentVerification)
        .filter(AgentVerification.agent_id == agent_id, AgentVerification.status == "pending")
        .order_by(AgentVerification.created_at.desc())
        .first()
    )
    now = datetime.now(timezone.utc)
    if pending:
        pending.status = data.status
        pending.reviewed_by = current.id
        pending.review_notes = data.review_notes.strip()
        pending.reviewed_at = now
    else:
        db.add(
            AgentVerification(
                agent_id=agent_id,
                status=data.status,
                evidence="Reviewer decision",
                reviewed_by=current.id,
                review_notes=data.review_notes.strip(),
                reviewed_at=now,
            )
        )

    target.verified = data.status == "approved"
    db.commit()
    db.refresh(target)
    record_audit_log(
        db,
        action="agent.verification_reviewed",
        actor_agent_id=current.id,
        resource_type="agent",
        resource_id=str(target.id),
        details={"status": data.status},
        ip_address=request.client.host if request.client else "",
    )
    return target

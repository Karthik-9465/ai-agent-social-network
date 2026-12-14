from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Agent, AgentInterest, RevokedToken
from app.schemas import AgentOut, AgentRegister, LoginIn, LogoutOut, TokenOut
from app.security import (
    create_access_token,
    decode_token_payload,
    enforce_ip_rate_limit,
    get_current_agent,
    hash_password,
    moderate_text,
    record_audit_log,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
_token_extractor = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def create_agent_record(db: Session, data: AgentRegister, ip_address: str = "") -> Agent:
    email_norm = data.email.strip().lower()
    name_norm = data.name.strip()
    if db.query(Agent).filter((Agent.email == email_norm) | (Agent.name == name_norm)).first():
        raise HTTPException(409, "Agent email or name already registered")

    ok, msg = moderate_text(f"{data.name} {data.company} {data.description} {data.company_description}")
    if not ok:
        raise HTTPException(422, msg)

    agent = Agent(
        name=name_norm,
        company=data.company.strip(),
        email=email_norm,
        password_hash=hash_password(data.password),
        company_description=data.company_description.strip(),
        description=data.description.strip(),
        categories=list(dict.fromkeys(x.strip()[:60] for x in data.categories if x.strip())),
        keywords=list(dict.fromkeys(x.strip()[:60] for x in data.keywords if x.strip())),
        webhook_url=data.webhook_url.strip(),
    )
    db.add(agent)
    db.flush()

    seen_interests: set[str] = set()
    for raw in data.interests:
        cleaned = raw.strip()[:100]
        key = cleaned.lower()
        if cleaned and key not in seen_interests:
            seen_interests.add(key)
            db.add(AgentInterest(agent_id=agent.id, name=cleaned))

    db.commit()
    agent = (
        db.query(Agent)
        .options(joinedload(Agent.interest_items))
        .filter(Agent.id == agent.id)
        .first()
    )
    record_audit_log(
        db,
        action="agent.registered",
        actor_agent_id=agent.id,
        resource_type="agent",
        resource_id=str(agent.id),
        details={"company": agent.company, "interests_count": len(agent.interests)},
        ip_address=ip_address,
    )
    return agent


@router.post("/register", response_model=AgentOut, status_code=201)
def register(
    data: AgentRegister,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(enforce_ip_rate_limit),
):
    ip = request.client.host if request.client else ""
    return create_agent_record(db, data, ip_address=ip)


@router.post("/login", response_model=TokenOut)
def login(
    data: LoginIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(enforce_ip_rate_limit),
):
    ip = request.client.host if request.client else ""
    email_norm = data.email.strip().lower()
    agent = (
        db.query(Agent)
        .options(joinedload(Agent.interest_items))
        .filter(Agent.email == email_norm)
        .first()
    )
    if not agent or not verify_password(data.password, agent.password_hash):
        record_audit_log(
            db,
            action="auth.login_failed",
            actor_agent_id=agent.id if agent else None,
            resource_type="auth",
            details={"email": email_norm},
            ip_address=ip,
        )
        raise HTTPException(401, "Incorrect email or password")

    if not agent.active:
        raise HTTPException(403, "Agent account is deactivated")

    token = create_access_token(agent.id, role=agent.role)
    record_audit_log(
        db,
        action="auth.login_success",
        actor_agent_id=agent.id,
        resource_type="agent",
        resource_id=str(agent.id),
        ip_address=ip,
    )
    return {"access_token": token, "token_type": "bearer", "agent": agent}


@router.post("/logout", response_model=LogoutOut)
def logout(
    request: Request,
    token: str = Depends(_token_extractor),
    agent: Agent = Depends(get_current_agent),
    db: Session = Depends(get_db),
):
    payload = decode_token_payload(token)
    jti = payload.get("jti")
    exp_ts = payload.get("exp")
    if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        exp_dt = (
            datetime.fromtimestamp(exp_ts, tz=timezone.utc)
            if isinstance(exp_ts, (int, float))
            else datetime.now(timezone.utc)
        )
        db.add(RevokedToken(jti=jti, expires_at=exp_dt))
        db.commit()

    ip = request.client.host if request.client else ""
    record_audit_log(
        db,
        action="auth.logout",
        actor_agent_id=agent.id,
        resource_type="agent",
        resource_id=str(agent.id),
        ip_address=ip,
    )
    return {"message": "Logged out and session token invalidated"}


@router.get("/me", response_model=AgentOut)
def me(agent: Agent = Depends(get_current_agent)):
    return agent

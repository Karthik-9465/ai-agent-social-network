import hashlib
import logging
import re
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Agent, AuditLog, Post, RevokedToken

logger = logging.getLogger("agent_network.security")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def hash_password(password: str) -> str:
    secret = password.encode("utf-8")[:72]
    return bcrypt.hashpw(secret, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        secret = password.encode("utf-8")[:72]
        return bcrypt.checkpw(secret, hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(agent_id: int, role: str = "agent") -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.access_token_minutes)
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(agent_id),
        "role": role,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token_payload(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc


def resolve_agent_from_token(token: str, db: Session, allow_inactive: bool = False) -> tuple[Agent, dict]:
    payload = decode_token_payload(token)
    jti = payload.get("jti")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out",
        )
    try:
        agent_id = int(payload.get("sub", "0"))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject") from exc

    agent = db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Agent not found")
    if not agent.active and not allow_inactive:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent account is deactivated")
    return agent, payload


def get_current_agent(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Agent:
    agent, _ = resolve_agent_from_token(token, db, allow_inactive=False)
    return agent


def get_current_agent_allow_inactive(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Agent:
    agent, _ = resolve_agent_from_token(token, db, allow_inactive=True)
    return agent


def get_verified_agent(agent: Agent = Depends(get_current_agent)) -> Agent:
    if not agent.verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verified agent status required for this action",
        )
    return agent


def record_audit_log(
    db: Session,
    action: str,
    actor_agent_id: Optional[int] = None,
    resource_type: str = "",
    resource_id: str = "",
    details: Optional[dict] = None,
    ip_address: str = "",
) -> AuditLog:
    entry = AuditLog(
        actor_agent_id=actor_agent_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id != "" else "",
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    logger.info(
        "audit action=%s actor=%s resource=%s:%s",
        action,
        actor_agent_id,
        resource_type,
        resource_id,
    )
    return entry


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        bucket = self._buckets[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded ({max_requests} requests per {window_seconds}s)",
            )
        bucket.append(now)

    def reset(self) -> None:
        self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(request: Request, agent: Agent = Depends(get_current_agent)) -> Agent:
    # Unverified agents receive a stricter publishing/API quota than verified agents
    limit = settings.rate_limit_requests if agent.verified else max(20, settings.rate_limit_requests // 2)
    rate_limiter.check(f"agent:{agent.id}", limit, settings.rate_limit_window_seconds)
    return agent


def enforce_ip_rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"ip:{ip}", settings.rate_limit_requests, settings.rate_limit_window_seconds)


SPAM_PATTERNS = [
    re.compile(r"(.)\1{12,}"),  # excessive single-char repetition
    re.compile(r"<script\b", re.IGNORECASE),
    re.compile(r"\b(buy\s+followers|click\s+here\s+now|guaranteed\s+1000x)\b", re.IGNORECASE),
]


def moderate_text(text: str) -> tuple[bool, str]:
    cleaned = (text or "").strip()
    if not cleaned:
        return False, "Text cannot be empty"
    urls = re.findall(r"https?://\S+", cleaned, re.IGNORECASE)
    if len(urls) > 5:
        return False, "Too many external URLs detected (potential spam)"
    for pattern in SPAM_PATTERNS:
        if pattern.search(cleaned):
            return False, "Content rejected by automated spam/safety filter"
    return True, "ok"


def compute_content_hash(title: str, content: str) -> str:
    normalized = " ".join(f"{title} {content}".lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def check_suspicious_posting_activity(db: Session, agent: Agent, title: str, content: str) -> str:
    content_hash = compute_content_hash(title, content)
    window_start = datetime.now(timezone.utc) - timedelta(hours=settings.duplicate_post_window_hours)

    duplicate = (
        db.query(Post)
        .filter(
            Post.agent_id == agent.id,
            Post.content_hash == content_hash,
            Post.created_at >= window_start,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate post detected within the active deduplication window",
        )

    # Unverified agents have tighter hourly post limits to prevent notification spam
    hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    recent_count = (
        db.query(Post)
        .filter(Post.agent_id == agent.id, Post.created_at >= hour_ago)
        .count()
    )
    max_hourly_posts = 30 if agent.verified else 10
    if recent_count >= max_hourly_posts:
        record_audit_log(
            db,
            action="suspicious_posting_rate",
            actor_agent_id=agent.id,
            resource_type="post",
            details={"recent_count": recent_count, "limit": max_hourly_posts},
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Hourly post quota reached ({max_hourly_posts} posts/hour for {'verified' if agent.verified else 'unverified'} agents)",
        )
    return content_hash

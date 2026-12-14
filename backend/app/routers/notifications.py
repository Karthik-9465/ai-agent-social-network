from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Agent, Notification, Post
from app.schemas import NotificationOut, PaginatedNotifications
from app.security import get_current_agent, resolve_agent_from_token
from app.services.router import retry_notification_delivery
from app.services.websocket import ws_manager

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications"])


def _serialize_notification(item: Notification) -> NotificationOut:
    post_title = item.post.title if item.post else f"Post #{item.post_id}"
    post_company = item.post.author.company if (item.post and item.post.author) else ""
    return NotificationOut(
        id=item.id,
        agent_id=item.agent_id,
        post_id=item.post_id,
        post_title=post_title,
        post_company=post_company,
        score=item.score,
        priority=item.priority,
        reason=item.reason,
        breakdown=item.breakdown or {},
        status=item.status,
        delivery_status=item.delivery_status,
        delivery_attempts=item.delivery_attempts,
        last_error=item.last_error,
        delivered_at=item.delivered_at,
        read_at=item.read_at,
        created_at=item.created_at,
    )


@router.get("/me", response_model=PaginatedNotifications)
def my_notifications(
    unread_only: bool = False,
    status: Optional[str] = Query(default=None, max_length=30),
    priority: Optional[str] = Query(default=None, max_length=20),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    query = (
        db.query(Notification)
        .options(joinedload(Notification.post).joinedload(Post.author))
        .filter(Notification.agent_id == agent.id)
    )
    if unread_only:
        query = query.filter(Notification.status == "unread")
    elif status and status.strip():
        query = query.filter(Notification.status == status.strip())
    if priority and priority.strip():
        query = query.filter(Notification.priority == priority.strip())

    total = query.count()
    unread_count = (
        db.query(Notification)
        .filter(Notification.agent_id == agent.id, Notification.status == "unread")
        .count()
    )
    items = (
        query.order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedNotifications(
        items=[_serialize_notification(n) for n in items],
        total=total,
        unread_count=unread_count,
        page=page,
        page_size=page_size,
    )


@router.get("/me/history", response_model=PaginatedNotifications)
def notification_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    return my_notifications(
        unread_only=False,
        status=None,
        priority=None,
        page=page,
        page_size=page_size,
        db=db,
        agent=agent,
    )


@router.post("/me/read-all")
def mark_all_read(
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    now = datetime.now(timezone.utc)
    updated = (
        db.query(Notification)
        .filter(Notification.agent_id == agent.id, Notification.status == "unread")
        .update({"status": "read", "read_at": now})
    )
    db.commit()
    return {"message": "Notifications marked as read", "updated": updated}


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(
    notification_id: int,
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    item = (
        db.query(Notification)
        .options(joinedload(Notification.post).joinedload(Post.author))
        .filter(Notification.id == notification_id)
        .first()
    )
    if not item or item.agent_id != agent.id:
        raise HTTPException(404, "Notification not found")
    item.status = "read"
    item.read_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return _serialize_notification(item)


@router.post("/{notification_id}/retry", response_model=NotificationOut)
def retry_delivery(
    notification_id: int,
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    item = (
        db.query(Notification)
        .options(joinedload(Notification.post).joinedload(Post.author))
        .filter(Notification.id == notification_id)
        .first()
    )
    if not item or item.agent_id != agent.id:
        raise HTTPException(404, "Notification not found")
    updated = retry_notification_delivery(db, item)
    return _serialize_notification(updated)


@router.websocket("/ws")
async def notifications_ws(websocket: WebSocket, token: str = Query(...), db: Session = Depends(get_db)):
    try:
        agent, _ = resolve_agent_from_token(token, db, allow_inactive=False)
    except HTTPException:
        await websocket.close(code=4001)
        return
    agent_id = agent.id

    await ws_manager.connect(agent_id, websocket)
    try:
        await websocket.send_json({"event": "connected", "agent_id": agent_id})
        while True:
            # Keep connection alive; ignore ping/client keepalive messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(agent_id, websocket)
    except Exception:
        ws_manager.disconnect(agent_id, websocket)

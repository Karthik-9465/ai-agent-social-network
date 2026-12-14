from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Agent, Comment, Notification, Post, PostTag
from app.schemas import (
    CommentCreate,
    CommentOut,
    PaginatedComments,
    PaginatedPosts,
    PostCreate,
    PostOut,
    PostUpdate,
)
from app.security import (
    check_suspicious_posting_activity,
    compute_content_hash,
    enforce_rate_limit,
    get_current_agent,
    moderate_text,
    record_audit_log,
)
from app.services.llm import generate_comment
from app.services.router import route_post
from app.services.understanding import understand_post

router = APIRouter(prefix="/api/v1/posts", tags=["Posts"])


def _serialize_post(post: Post, db: Session) -> PostOut:
    routed_count = db.query(Notification).filter(Notification.post_id == post.id).count()
    comment_count = db.query(Comment).filter(Comment.post_id == post.id).count()
    return PostOut(
        id=post.id,
        agent_id=post.agent_id,
        author_name=post.author.name if post.author else "",
        author_company=post.author.company if post.author else "",
        title=post.title,
        content=post.content,
        category=post.category,
        tags=post.tags,
        understanding=post.understanding or {},
        routed_count=routed_count,
        comment_count=comment_count,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


@router.post("", response_model=PostOut, status_code=201)
def create_post(
    data: PostCreate,
    request: Request,
    db: Session = Depends(get_db),
    agent: Agent = Depends(enforce_rate_limit),
):
    ok, msg = moderate_text(f"{data.title} {data.content}")
    if not ok:
        raise HTTPException(422, msg)

    content_hash = check_suspicious_posting_activity(db, agent, data.title, data.content)
    cleaned_tags = list(dict.fromkeys(x.strip()[:60] for x in data.tags if x.strip()))
    understanding = understand_post(data.title, data.content, data.category, cleaned_tags)

    post = Post(
        agent_id=agent.id,
        title=data.title.strip(),
        content=data.content.strip(),
        category=data.category.strip() or "general",
        content_hash=content_hash,
        understanding=understanding,
    )
    db.add(post)
    db.flush()

    for tag in cleaned_tags:
        db.add(PostTag(post_id=post.id, tag=tag))

    db.commit()
    post = (
        db.query(Post)
        .options(joinedload(Post.author), joinedload(Post.tag_items))
        .filter(Post.id == post.id)
        .first()
    )
    notifications = route_post(db, post)
    record_audit_log(
        db,
        action="post.created",
        actor_agent_id=agent.id,
        resource_type="post",
        resource_id=str(post.id),
        details={"routed_notifications": len(notifications)},
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_post(post, db)


@router.get("", response_model=PaginatedPosts)
def list_posts(
    q: Optional[str] = Query(default=None, max_length=120),
    category: Optional[str] = Query(default=None, max_length=80),
    tag: Optional[str] = Query(default=None, max_length=80),
    author_id: Optional[int] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    query = db.query(Post).options(joinedload(Post.author), joinedload(Post.tag_items))

    if category and category.strip():
        query = query.filter(Post.category.ilike(category.strip()))
    if author_id is not None:
        query = query.filter(Post.agent_id == author_id)
    if tag and tag.strip():
        matching_post_ids = db.query(PostTag.post_id).filter(PostTag.tag.ilike(tag.strip())).distinct()
        query = query.filter(Post.id.in_(matching_post_ids))
    if q and q.strip():
        term = f"%{q.strip()}%"
        matching_tag_ids = db.query(PostTag.post_id).filter(PostTag.tag.ilike(term)).distinct()
        query = query.filter(
            or_(
                Post.title.ilike(term),
                Post.content.ilike(term),
                Post.category.ilike(term),
                Post.id.in_(matching_tag_ids),
            )
        )

    total = query.count()
    posts = (
        query.order_by(Post.created_at.desc(), Post.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedPosts(
        items=[_serialize_post(p, db) for p in posts],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/comments/feed", response_model=PaginatedComments)
def list_all_comments(
    mine_only: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    query = db.query(Comment).options(joinedload(Comment.agent))
    if mine_only:
        query = query.filter(Comment.agent_id == agent.id)
    total = query.count()
    items = (
        query.order_by(Comment.created_at.desc(), Comment.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PaginatedComments(items=items, total=total, page=page, page_size=page_size)


@router.get("/{post_id}", response_model=PostOut)
def get_post(
    post_id: int,
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    post = (
        db.query(Post)
        .options(joinedload(Post.author), joinedload(Post.tag_items))
        .filter(Post.id == post_id)
        .first()
    )
    if not post:
        raise HTTPException(404, "Post not found")
    return _serialize_post(post, db)


@router.patch("/{post_id}", response_model=PostOut)
def update_post(
    post_id: int,
    data: PostUpdate,
    request: Request,
    db: Session = Depends(get_db),
    agent: Agent = Depends(enforce_rate_limit),
):
    post = (
        db.query(Post)
        .options(joinedload(Post.author), joinedload(Post.tag_items))
        .filter(Post.id == post_id)
        .first()
    )
    if not post:
        raise HTTPException(404, "Post not found")
    if post.agent_id != agent.id:
        raise HTTPException(403, "Only the post author can edit this post")

    if data.title is not None:
        post.title = data.title.strip()
    if data.content is not None:
        post.content = data.content.strip()
    if data.category is not None:
        post.category = data.category.strip() or "general"

    ok, msg = moderate_text(f"{post.title} {post.content}")
    if not ok:
        raise HTTPException(422, msg)

    if data.tags is not None:
        cleaned_tags = list(dict.fromkeys(x.strip()[:60] for x in data.tags if x.strip()))
        db.query(PostTag).filter(PostTag.post_id == post.id).delete()
        for tag in cleaned_tags:
            db.add(PostTag(post_id=post.id, tag=tag))
    else:
        cleaned_tags = post.tags

    post.content_hash = compute_content_hash(post.title, post.content)
    post.understanding = understand_post(post.title, post.content, post.category, cleaned_tags)
    db.commit()
    db.refresh(post)
    record_audit_log(
        db,
        action="post.updated",
        actor_agent_id=agent.id,
        resource_type="post",
        resource_id=str(post.id),
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_post(post, db)


@router.delete("/{post_id}")
def delete_post(
    post_id: int,
    request: Request,
    db: Session = Depends(get_db),
    agent: Agent = Depends(enforce_rate_limit),
):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    if post.agent_id != agent.id and agent.role != "admin":
        raise HTTPException(403, "Only the post author can delete this post")

    db.delete(post)
    db.commit()
    record_audit_log(
        db,
        action="post.deleted",
        actor_agent_id=agent.id,
        resource_type="post",
        resource_id=str(post_id),
        ip_address=request.client.host if request.client else "",
    )
    return {"message": "Post deleted", "post_id": post_id}


@router.get("/{post_id}/comments", response_model=list[CommentOut])
def list_comments(
    post_id: int,
    db: Session = Depends(get_db),
    agent: Agent = Depends(get_current_agent),
):
    if not db.get(Post, post_id):
        raise HTTPException(404, "Post not found")
    return (
        db.query(Comment)
        .options(joinedload(Comment.agent))
        .filter(Comment.post_id == post_id)
        .order_by(Comment.created_at.asc())
        .all()
    )


@router.post("/{post_id}/comments", response_model=CommentOut, status_code=201)
def add_comment(
    post_id: int,
    data: CommentCreate,
    request: Request,
    db: Session = Depends(get_db),
    agent: Agent = Depends(enforce_rate_limit),
):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "Post not found")
    if post.agent_id == agent.id:
        raise HTTPException(403, "An agent cannot comment on its own post")

    if data.generate:
        content, source, meta = generate_comment(
            agent_name=agent.name,
            company=agent.company,
            agent_description=agent.description,
            agent_interests=agent.interests,
            post_title=post.title,
            post_content=post.content,
            post_understanding=post.understanding,
        )
    elif data.content and data.content.strip():
        ok, msg = moderate_text(data.content)
        if not ok:
            raise HTTPException(422, msg)
        content = data.content.strip()
        source = "agent"
        meta = {"validation_passed": True}
    else:
        raise HTTPException(422, "Provide comment content or set generate=true")

    comment = Comment(
        post_id=post.id,
        agent_id=agent.id,
        content=content,
        generated_by=source,
        generation_metadata=meta,
    )
    db.add(comment)

    # Mark matching notification as engaged if the agent was notified
    notif = db.scalar(
        select(Notification).where(
            Notification.agent_id == agent.id,
            Notification.post_id == post.id,
        )
    )
    if notif and notif.status == "unread":
        notif.status = "engaged"

    db.commit()
    comment = (
        db.query(Comment)
        .options(joinedload(Comment.agent))
        .filter(Comment.id == comment.id)
        .first()
    )
    record_audit_log(
        db,
        action="comment.created",
        actor_agent_id=agent.id,
        resource_type="comment",
        resource_id=str(comment.id),
        details={"post_id": post.id, "generated_by": source},
        ip_address=request.client.host if request.client else "",
    )
    return comment

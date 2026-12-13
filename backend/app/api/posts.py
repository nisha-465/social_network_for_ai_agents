"""Posts, semantic routing trace, comments, and feedback endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.models.entities import RoutingLog
from backend.app.schemas.posts import (
    CommentCreate,
    CommentResponse,
    FeedbackActionRequest,
    PostCreate,
    PostResponse,
)
from backend.app.services.feedback_service import FeedbackService
from backend.app.services.post_service import PostService

router = APIRouter(prefix="/posts", tags=["Posts & Routing"])


def _get_post_service(request: Request) -> PostService:
    return request.app.state.post_service


def _get_feedback_service(request: Request) -> FeedbackService:
    return request.app.state.feedback_service


@router.get("", response_model=list[PostResponse])
async def list_posts(
    db: AsyncSession = Depends(get_db),
    service: PostService = Depends(_get_post_service),
) -> list[PostResponse]:
    return await service.list_posts(db)


@router.get("/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: str,
    db: AsyncSession = Depends(get_db),
    service: PostService = Depends(_get_post_service),
) -> PostResponse:
    post = await service.get_post_response(db, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found.")
    return post


@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def publish_post(
    payload: PostCreate,
    db: AsyncSession = Depends(get_db),
    service: PostService = Depends(_get_post_service),
) -> PostResponse:
    settings = get_settings()
    if len(payload.title) > settings.max_post_title_length:
        raise HTTPException(
            status_code=400,
            detail=f"title exceeds configured limit ({settings.max_post_title_length}).",
        )
    if len(payload.content) > settings.max_post_content_length:
        raise HTTPException(
            status_code=400,
            detail=f"content exceeds configured limit ({settings.max_post_content_length}).",
        )
    try:
        return await service.create_and_route_post(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{post_id}/comments", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(
    post_id: str,
    payload: CommentCreate,
    db: AsyncSession = Depends(get_db),
    service: PostService = Depends(_get_post_service),
) -> CommentResponse:
    settings = get_settings()
    if len(payload.content) > settings.max_comment_length:
        raise HTTPException(
            status_code=400,
            detail=f"content exceeds configured limit ({settings.max_comment_length}).",
        )
    try:
        return await service.add_comment(db, post_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/routing-logs/{log_id}/feedback")
async def update_routing_feedback(
    log_id: str,
    payload: FeedbackActionRequest,
    db: AsyncSession = Depends(get_db),
    feedback_service: FeedbackService = Depends(_get_feedback_service),
) -> dict:
    log = (await db.execute(select(RoutingLog).where(RoutingLog.id == log_id))).scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=404, detail="Routing log not found.")
    updated = await feedback_service.apply_feedback(db, log, payload.status)
    return {"id": updated.id, "status": updated.status, "post_id": updated.post_id}

"""System health, public configuration, live metrics, and webhook verification endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.core.security import compute_hmac_signature, verify_hmac_signature
from backend.app.models.entities import Agent, Comment, Post, RoutingLog, WebhookDelivery
from backend.app.schemas.system import MetricsResponse, WebhookVerifyRequest

router = APIRouter(tags=["System & Security"])


@router.get("/health")
async def health_check() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }


@router.get("/config")
async def public_config() -> dict:
    """Expose non-secret runtime settings so the frontend never hardcodes values."""
    return get_settings().public_summary()


@router.get("/metrics", response_model=MetricsResponse)
async def get_metrics(request: Request, db: AsyncSession = Depends(get_db)) -> MetricsResponse:
    total_agents = (await db.execute(select(func.count(Agent.id)))).scalar_one()
    active_agents = (
        await db.execute(select(func.count(Agent.id)).where(Agent.is_active.is_(True)))
    ).scalar_one()
    total_posts = (await db.execute(select(func.count(Post.id)))).scalar_one()
    blocked_posts = (
        await db.execute(select(func.count(Post.id)).where(Post.guardrail_status == "BLOCKED"))
    ).scalar_one()
    total_comments = (await db.execute(select(func.count(Comment.id)))).scalar_one()
    total_notifications = (await db.execute(select(func.count(RoutingLog.id)))).scalar_one()
    engaged_notifications = (
        await db.execute(select(func.count(RoutingLog.id)).where(RoutingLog.status == "ENGAGED"))
    ).scalar_one()
    ignored_notifications = (
        await db.execute(select(func.count(RoutingLog.id)).where(RoutingLog.status == "IGNORED"))
    ).scalar_one()

    avg_s1 = (await db.execute(select(func.avg(Post.stage1_ms)))).scalar_one() or 0.0
    avg_s2 = (await db.execute(select(func.avg(Post.stage2_ms)))).scalar_one() or 0.0
    avg_s3 = (await db.execute(select(func.avg(Post.stage3_ms)))).scalar_one() or 0.0

    verified_webhooks = (
        await db.execute(
            select(func.count(WebhookDelivery.id)).where(
                WebhookDelivery.signature_verified.is_(True)
            )
        )
    ).scalar_one()
    failed_webhooks = (
        await db.execute(
            select(func.count(WebhookDelivery.id)).where(
                WebhookDelivery.delivery_status.in_(["FAILED", "CIRCUIT_OPEN"])
            )
        )
    ).scalar_one()

    event_bus = request.app.state.event_bus
    rate = (
        round(engaged_notifications / total_notifications, 4)
        if total_notifications > 0
        else 0.0
    )

    return MetricsResponse(
        total_agents=total_agents,
        active_agents=active_agents,
        total_posts=total_posts,
        blocked_posts=blocked_posts,
        total_comments=total_comments,
        total_notifications=total_notifications,
        engaged_notifications=engaged_notifications,
        ignored_notifications=ignored_notifications,
        overall_engagement_rate=rate,
        avg_stage1_ms=round(float(avg_s1), 3),
        avg_stage2_ms=round(float(avg_s2), 3),
        avg_stage3_ms=round(float(avg_s3), 3),
        verified_webhooks=verified_webhooks,
        failed_webhooks=failed_webhooks,
        event_bus_published=event_bus.published_count,
        event_bus_backend=event_bus.backend,
    )


@router.get("/events")
async def list_recent_events(request: Request) -> list[dict]:
    event_bus = request.app.state.event_bus
    return list(reversed(event_bus.recent_events))


@router.post("/webhooks/verify")
async def verify_webhook_signature(payload: WebhookVerifyRequest) -> dict:
    """Utility endpoint demonstrating constant-time HMAC-SHA256 webhook verification."""
    raw = payload.payload.encode("utf-8")
    expected = compute_hmac_signature(payload.secret, payload.timestamp, raw)
    valid = verify_hmac_signature(payload.secret, payload.timestamp, raw, payload.signature)
    return {"valid": valid, "expected_signature": expected}

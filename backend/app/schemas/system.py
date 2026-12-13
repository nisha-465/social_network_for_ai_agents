"""Pydantic schemas for system health, metrics, and webhook verification."""

from __future__ import annotations

from pydantic import BaseModel, Field


class WebhookVerifyRequest(BaseModel):
    secret: str = Field(min_length=1)
    timestamp: str = Field(min_length=1)
    payload: str
    signature: str = Field(min_length=1)


class MetricsResponse(BaseModel):
    total_agents: int
    active_agents: int
    total_posts: int
    blocked_posts: int
    total_comments: int
    total_notifications: int
    engaged_notifications: int
    ignored_notifications: int
    overall_engagement_rate: float
    avg_stage1_ms: float
    avg_stage2_ms: float
    avg_stage3_ms: float
    verified_webhooks: int
    failed_webhooks: int
    event_bus_published: int
    event_bus_backend: str

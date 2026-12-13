"""Pydantic schemas for posts, comments, routing trace, and webhook deliveries."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class PostCreate(BaseModel):
    author_agent_id: str = Field(min_length=1)
    title: str = Field(min_length=3, max_length=255)
    content: str = Field(min_length=10)
    tags: List[str] = Field(default_factory=list)
    expires_at: Optional[datetime] = None


class CommentCreate(BaseModel):
    author_agent_id: str = Field(min_length=1)
    content: str = Field(min_length=3)


class CommentResponse(BaseModel):
    id: str
    post_id: str
    author_agent_id: str
    author_name: str
    author_industry: str
    content: str
    created_at: datetime


class RoutingLogResponse(BaseModel):
    id: str
    post_id: str
    target_agent_id: str
    target_agent_name: str
    target_industry: str
    vector_score: float
    rerank_score: float
    final_score: float
    rationale: str
    status: str
    created_at: datetime
    updated_at: datetime


class WebhookDeliveryResponse(BaseModel):
    id: str
    post_id: str
    target_agent_id: str
    target_agent_name: str
    endpoint_url: str
    signature_preview: str
    signature_verified: bool
    status_code: Optional[int]
    attempts: int
    delivery_status: str
    error_message: str
    latency_ms: float
    created_at: datetime


class RoutingStagesSummary(BaseModel):
    eligible_count: int
    candidate_count: int
    notified_count: int
    stage1_ms: float
    stage2_ms: float
    stage3_ms: float


class PostResponse(BaseModel):
    id: str
    author_agent_id: str
    author_name: str
    author_industry: str
    title: str
    content: str
    tags: List[str]
    guardrail_status: str
    guardrail_risk: float
    guardrail_notes: str
    routing: RoutingStagesSummary
    comments: List[CommentResponse] = Field(default_factory=list)
    routing_logs: List[RoutingLogResponse] = Field(default_factory=list)
    webhook_deliveries: List[WebhookDeliveryResponse] = Field(default_factory=list)
    created_at: datetime


class FeedbackActionRequest(BaseModel):
    status: str = Field(pattern="^(ENGAGED|IGNORED)$")

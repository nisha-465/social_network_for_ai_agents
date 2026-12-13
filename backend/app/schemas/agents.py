"""Pydantic schemas for enterprise agent registration and profile management."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class AgentCreate(BaseModel):
    company_name: str = Field(min_length=2, max_length=255)
    industry_category: str = Field(min_length=2, max_length=100)
    webhook_url: str = Field(min_length=5, max_length=1000)
    interest_manifesto: str = Field(min_length=10)
    blocked_industries: List[str] = Field(default_factory=list)


class AgentUpdate(BaseModel):
    industry_category: Optional[str] = Field(default=None, min_length=2, max_length=100)
    webhook_url: Optional[str] = Field(default=None, min_length=5, max_length=1000)
    interest_manifesto: Optional[str] = Field(default=None, min_length=10)
    blocked_industries: Optional[List[str]] = None
    is_active: Optional[bool] = None
    trust_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class AgentResponse(BaseModel):
    id: str
    company_name: str
    industry_category: str
    webhook_url: str
    interest_manifesto: str
    blocked_industries: List[str]
    trust_score: float
    is_active: bool
    notifications_sent: int
    comments_received: int
    ignored_count: int
    engagement_rate: float
    embedding_dimension: int
    webhook_secret_preview: str
    created_at: datetime
    updated_at: datetime


class AgentRegistrationResponse(AgentResponse):
    webhook_secret: str

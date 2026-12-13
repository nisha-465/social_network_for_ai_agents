"""Environment-driven application configuration using pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """All runtime parameters are sourced from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str
    app_version: str
    app_env: str
    app_host: str
    app_port: int
    api_prefix: str
    cors_origins: List[str] = Field(default_factory=list)
    frontend_dir: str

    # Database
    database_url: str
    db_echo: bool = False

    # Event bus
    event_bus_backend: str
    redis_url: str
    redis_stream_name: str
    redis_consumer_group: str

    # Multi-stage routing parameters
    routing_top_k: int = Field(ge=1)
    routing_max_notifications: int = Field(ge=1)
    routing_rerank_threshold: float = Field(ge=0.0, le=1.0)
    routing_vector_weight: float = Field(ge=0.0, le=1.0)
    routing_rerank_weight: float = Field(ge=0.0, le=1.0)
    routing_trust_floor: float = Field(ge=0.0, le=1.0)
    routing_negative_shift_alpha: float = Field(ge=0.0, le=1.0)
    routing_positive_shift_alpha: float = Field(ge=0.0, le=1.0)
    routing_negative_shift_min_ignores: int = Field(ge=1)
    embedding_dimension: int = Field(ge=8)

    # Provider selection
    embedding_provider: str
    embedding_model: str
    reranker_provider: str
    reranker_model: str
    guardrail_provider: str
    guardrail_model: str

    # Cloud provider settings
    openai_api_key: str = ""
    openai_base_url: str
    openai_embedding_model: str
    openai_judge_model: str

    gemini_api_key: str = ""
    gemini_base_url: str
    gemini_embedding_model: str
    gemini_judge_model: str

    cohere_api_key: str = ""
    cohere_base_url: str
    cohere_rerank_model: str

    provider_timeout_seconds: float = Field(gt=0.0)

    # Security, data & limits
    security_patterns_path: str
    seed_agents_path: str
    seed_on_startup: bool = True
    default_trust_score: float = Field(ge=0.0, le=1.0)
    max_post_title_length: int = Field(ge=10)
    max_post_content_length: int = Field(ge=50)
    max_comment_length: int = Field(ge=20)
    max_manifesto_length: int = Field(ge=20)
    guardrail_risk_threshold: float = Field(ge=0.0, le=1.0)

    # Webhook delivery
    webhook_signature_header: str
    webhook_timestamp_header: str
    webhook_timeout_seconds: float = Field(gt=0.0)
    webhook_max_retries: int = Field(ge=0)
    webhook_backoff_base_seconds: float = Field(ge=0.0)
    webhook_circuit_breaker_threshold: int = Field(ge=1)
    webhook_circuit_breaker_reset_seconds: int = Field(ge=1)
    webhook_demo_enabled: bool = True
    webhook_default_secret_bytes: int = Field(ge=16)

    def resolve_path(self, relative_or_absolute: str) -> Path:
        """Resolve a configured path relative to the repository root."""
        candidate = Path(relative_or_absolute)
        if candidate.is_absolute():
            return candidate
        return PROJECT_ROOT / candidate

    def active_embedding_model(self) -> str:
        """Return the effective embedding model name for the active provider."""
        provider = self.embedding_provider.lower()
        if provider == "openai":
            return self.openai_embedding_model
        if provider == "gemini":
            return self.gemini_embedding_model
        return self.embedding_model

    def active_reranker_model(self) -> str:
        """Return the effective reranker model name for the active provider."""
        provider = self.reranker_provider.lower()
        if provider == "cohere":
            return self.cohere_rerank_model
        if provider == "openai":
            return self.openai_judge_model
        if provider == "gemini":
            return self.gemini_judge_model
        return self.reranker_model

    def public_summary(self) -> dict:
        """Safe non-secret runtime configuration summary exposed to the UI."""
        return {
            "app_name": self.app_name,
            "app_version": self.app_version,
            "api_prefix": self.api_prefix,
            "event_bus_backend": self.event_bus_backend,
            "database_dialect": self.database_url.split(":", 1)[0],
            "embedding_provider": self.embedding_provider,
            "embedding_model": self.active_embedding_model(),
            "embedding_dimension": self.embedding_dimension,
            "reranker_provider": self.reranker_provider,
            "reranker_model": self.active_reranker_model(),
            "guardrail_provider": self.guardrail_provider,
            "guardrail_model": self.guardrail_model,
            "routing": {
                "top_k": self.routing_top_k,
                "max_notifications": self.routing_max_notifications,
                "rerank_threshold": self.routing_rerank_threshold,
                "vector_weight": self.routing_vector_weight,
                "rerank_weight": self.routing_rerank_weight,
                "trust_floor": self.routing_trust_floor,
                "negative_shift_alpha": self.routing_negative_shift_alpha,
                "positive_shift_alpha": self.routing_positive_shift_alpha,
            },
            "security": {
                "guardrail_risk_threshold": self.guardrail_risk_threshold,
                "signature_header": self.webhook_signature_header,
                "timestamp_header": self.webhook_timestamp_header,
                "max_post_title_length": self.max_post_title_length,
                "max_post_content_length": self.max_post_content_length,
                "max_comment_length": self.max_comment_length,
                "max_manifesto_length": self.max_manifesto_length,
            },
            "webhooks": {
                "max_retries": self.webhook_max_retries,
                "timeout_seconds": self.webhook_timeout_seconds,
                "circuit_breaker_threshold": self.webhook_circuit_breaker_threshold,
            },
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()

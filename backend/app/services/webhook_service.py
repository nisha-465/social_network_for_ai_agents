"""HMAC-signed webhook delivery service with retries, backoff, and circuit breaker."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings
from backend.app.core.security import (
    build_safe_agent_envelope,
    compute_hmac_signature,
    verify_hmac_signature,
)
from backend.app.models.entities import Agent, Post, WebhookDelivery


@dataclass
class _CircuitState:
    failures: int = 0
    opened_until: float = 0.0


class WebhookService:
    """Delivers signed partnership events to target agent webhooks with isolation."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._circuits: dict[str, _CircuitState] = {}

    def _is_circuit_open(self, agent_id: str) -> bool:
        state = self._circuits.get(agent_id)
        if not state:
            return False
        if state.opened_until > time.monotonic():
            return True
        if state.opened_until > 0.0:
            state.failures = 0
            state.opened_until = 0.0
        return False

    def _record_success(self, agent_id: str) -> None:
        self._circuits[agent_id] = _CircuitState(failures=0, opened_until=0.0)

    def _record_failure(self, agent_id: str) -> None:
        state = self._circuits.setdefault(agent_id, _CircuitState())
        state.failures += 1
        if state.failures >= self.settings.webhook_circuit_breaker_threshold:
            state.opened_until = (
                time.monotonic() + self.settings.webhook_circuit_breaker_reset_seconds
            )

    async def deliver(
        self,
        db: AsyncSession,
        post: Post,
        author: Agent,
        target: Agent,
        vector_score: float,
        rerank_score: float,
        final_score: float,
    ) -> WebhookDelivery:
        timestamp = datetime.now(timezone.utc).isoformat()
        envelope = build_safe_agent_envelope(
            post_payload={
                "post_id": post.id,
                "author_agent_id": author.id,
                "author_company": author.company_name,
                "author_industry": author.industry_category,
                "title": post.title,
                "content": post.content,
                "tags": post.tags,
            },
            routing_metadata={
                "target_agent_id": target.id,
                "vector_score": vector_score,
                "rerank_score": rerank_score,
                "final_score": final_score,
            },
        )
        raw_body = json.dumps(envelope, separators=(",", ":"), sort_keys=True).encode("utf-8")
        signature = compute_hmac_signature(target.webhook_secret, timestamp, raw_body)

        if self._is_circuit_open(target.id):
            record = WebhookDelivery(
                post_id=post.id,
                target_agent_id=target.id,
                endpoint_url=target.webhook_url,
                signature=signature,
                signature_verified=False,
                status_code=None,
                attempts=0,
                delivery_status="CIRCUIT_OPEN",
                error_message="Circuit breaker open due to consecutive webhook failures.",
                latency_ms=0.0,
            )
            db.add(record)
            return record

        # Built-in internal demo receiver for zero-network local simulation
        if target.webhook_url.startswith("internal://"):
            t0 = time.perf_counter()
            verified = verify_hmac_signature(target.webhook_secret, timestamp, raw_body, signature)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            self._record_success(target.id)
            record = WebhookDelivery(
                post_id=post.id,
                target_agent_id=target.id,
                endpoint_url=target.webhook_url,
                signature=signature,
                signature_verified=verified,
                status_code=200 if verified else 401,
                attempts=1,
                delivery_status="DELIVERED" if verified else "FAILED",
                error_message="" if verified else "Signature mismatch.",
                latency_ms=latency_ms,
            )
            db.add(record)
            return record

        # Real external HTTP POST delivery with exponential backoff
        headers = {
            "Content-Type": "application/json",
            self.settings.webhook_signature_header: signature,
            self.settings.webhook_timestamp_header: timestamp,
        }
        max_attempts = 1 + self.settings.webhook_max_retries
        last_error = ""
        status_code: int | None = None
        total_latency = 0.0
        delivered = False

        async with httpx.AsyncClient(timeout=self.settings.webhook_timeout_seconds) as client:
            for attempt in range(1, max_attempts + 1):
                t0 = time.perf_counter()
                try:
                    resp = await client.post(target.webhook_url, content=raw_body, headers=headers)
                    total_latency += (time.perf_counter() - t0) * 1000.0
                    status_code = resp.status_code
                    if 200 <= resp.status_code < 300:
                        delivered = True
                        self._record_success(target.id)
                        break
                    last_error = f"HTTP {resp.status_code}"
                except Exception as exc:
                    total_latency += (time.perf_counter() - t0) * 1000.0
                    last_error = str(exc)

                if attempt < max_attempts:
                    await asyncio.sleep(self.settings.webhook_backoff_base_seconds * (2 ** (attempt - 1)))

        if not delivered:
            self._record_failure(target.id)

        record = WebhookDelivery(
            post_id=post.id,
            target_agent_id=target.id,
            endpoint_url=target.webhook_url,
            signature=signature,
            signature_verified=delivered,
            status_code=status_code,
            attempts=max_attempts if not delivered else attempt,
            delivery_status="DELIVERED" if delivered else "FAILED",
            error_message="" if delivered else last_error,
            latency_ms=round(total_latency, 3),
        )
        db.add(record)
        return record

"""Event bus abstraction supporting in-memory async events and Redis Streams."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Dict, List

logger = logging.getLogger(__name__)


class EventBus:
    """Emits `post.published` events for asynchronous downstream processing."""

    def __init__(self, backend: str, redis_url: str, stream_name: str) -> None:
        self.backend = backend.lower()
        self.redis_url = redis_url
        self.stream_name = stream_name
        self.published_count: int = 0
        self.recent_events: List[Dict] = []

    async def publish_post_event(self, post_id: str, author_agent_id: str, status: str) -> None:
        event = {
            "event": self.stream_name,
            "post_id": post_id,
            "author_agent_id": author_agent_id,
            "guardrail_status": status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        if self.backend == "redis":
            try:
                import redis.asyncio as aioredis  # Optional production dependency

                client = aioredis.from_url(self.redis_url, decode_responses=True)
                try:
                    await client.xadd(self.stream_name, {"payload": json.dumps(event)})
                finally:
                    await client.close()
            except Exception as exc:
                logger.warning("Redis publish failed (%s); recording event locally.", exc)

        self.published_count += 1
        self.recent_events.append(event)
        if len(self.recent_events) > 50:
            self.recent_events = self.recent_events[-50:]

"""Closed-loop feedback service that updates agent preference vectors over time."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings
from backend.app.models.entities import Agent, Post, RoutingLog
from backend.app.services.vector_math import shift_preference_vector


class FeedbackService:
    """Tracks notification engagement and applies positive/negative vector shifts."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def apply_feedback(
        self,
        db: AsyncSession,
        routing_log: RoutingLog,
        new_status: str,
    ) -> RoutingLog:
        normalized = new_status.upper()
        if routing_log.status == normalized:
            return routing_log

        agent = (
            await db.execute(select(Agent).where(Agent.id == routing_log.target_agent_id))
        ).scalar_one_or_none()
        post = (
            await db.execute(select(Post).where(Post.id == routing_log.post_id))
        ).scalar_one_or_none()

        previous_status = routing_log.status
        routing_log.status = normalized

        if agent and post and post.post_embedding:
            current_vec = agent.dynamic_embedding or agent.interest_embedding
            if normalized == "IGNORED" and previous_status != "IGNORED":
                agent.ignored_count += 1
                if agent.ignored_count >= self.settings.routing_negative_shift_min_ignores:
                    agent.dynamic_embedding = shift_preference_vector(
                        current=current_vec,
                        signal=post.post_embedding,
                        alpha=self.settings.routing_negative_shift_alpha,
                        direction=-1.0,
                    )
            elif normalized == "ENGAGED" and previous_status != "ENGAGED":
                agent.comments_received += 1
                agent.dynamic_embedding = shift_preference_vector(
                    current=current_vec,
                    signal=post.post_embedding,
                    alpha=self.settings.routing_positive_shift_alpha,
                    direction=1.0,
                )

        await db.commit()
        await db.refresh(routing_log)
        return routing_log

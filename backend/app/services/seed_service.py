"""Loads initial enterprise agents from external JSON configuration."""

from __future__ import annotations

import json
import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings
from backend.app.models.entities import Agent
from backend.app.schemas.agents import AgentCreate
from backend.app.services.agent_service import AgentService

logger = logging.getLogger(__name__)


async def seed_initial_agents(
    db: AsyncSession,
    settings: Settings,
    agent_service: AgentService,
) -> int:
    """Seed enterprise agents only when the database is empty."""
    if not settings.seed_on_startup:
        return 0

    existing_count = (await db.execute(select(func.count(Agent.id)))).scalar_one()
    if existing_count > 0:
        return 0

    seed_path = settings.resolve_path(settings.seed_agents_path)
    if not seed_path.exists():
        logger.warning("Seed file not found at %s", seed_path)
        return 0

    raw_items = json.loads(seed_path.read_text(encoding="utf-8"))
    created = 0
    for item in raw_items:
        await agent_service.register_agent(db, AgentCreate(**item))
        created += 1
    logger.info("Seeded %d enterprise agents from %s", created, seed_path.name)
    return created

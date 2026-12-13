"""Agent registration, update, and serialization service."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings
from backend.app.core.security import generate_webhook_secret
from backend.app.models.entities import Agent
from backend.app.providers.base import EmbeddingProvider
from backend.app.schemas.agents import AgentCreate, AgentRegistrationResponse, AgentResponse, AgentUpdate


def _engagement_rate(agent: Agent) -> float:
    if agent.notifications_sent <= 0:
        return 0.0
    return round(agent.comments_received / agent.notifications_sent, 4)


def _secret_preview(secret: str) -> str:
    if len(secret) <= 8:
        return "****"
    return f"{secret[:4]}...{secret[-4:]}"


def serialize_agent(agent: Agent) -> AgentResponse:
    return AgentResponse(
        id=agent.id,
        company_name=agent.company_name,
        industry_category=agent.industry_category,
        webhook_url=agent.webhook_url,
        interest_manifesto=agent.interest_manifesto,
        blocked_industries=list(agent.blocked_industries or []),
        trust_score=round(agent.trust_score, 3),
        is_active=agent.is_active,
        notifications_sent=agent.notifications_sent,
        comments_received=agent.comments_received,
        ignored_count=agent.ignored_count,
        engagement_rate=_engagement_rate(agent),
        embedding_dimension=len(agent.interest_embedding or []),
        webhook_secret_preview=_secret_preview(agent.webhook_secret),
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


class AgentService:
    def __init__(self, settings: Settings, embedder: EmbeddingProvider) -> None:
        self.settings = settings
        self.embedder = embedder

    async def list_agents(self, db: AsyncSession) -> list[AgentResponse]:
        rows = (await db.execute(select(Agent).order_by(Agent.created_at.asc()))).scalars().all()
        return [serialize_agent(row) for row in rows]

    async def get_agent(self, db: AsyncSession, agent_id: str) -> Agent | None:
        return (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()

    async def register_agent(
        self, db: AsyncSession, payload: AgentCreate
    ) -> AgentRegistrationResponse:
        existing = (
            await db.execute(select(Agent).where(Agent.company_name == payload.company_name.strip()))
        ).scalar_one_or_none()
        if existing:
            raise ValueError(f"Agent '{payload.company_name}' is already registered.")

        manifesto_text = payload.interest_manifesto.strip()
        embed_input = f"{payload.company_name} | {payload.industry_category} | {manifesto_text}"
        vector = await self.embedder.embed(embed_input)
        secret = generate_webhook_secret(self.settings.webhook_default_secret_bytes)

        agent = Agent(
            company_name=payload.company_name.strip(),
            industry_category=payload.industry_category.strip(),
            webhook_url=payload.webhook_url.strip(),
            webhook_secret=secret,
            interest_manifesto=manifesto_text,
            blocked_industries=[b.strip() for b in payload.blocked_industries if b.strip()],
            interest_embedding=vector,
            dynamic_embedding=list(vector),
            trust_score=self.settings.default_trust_score,
            is_active=True,
        )
        db.add(agent)
        await db.commit()
        await db.refresh(agent)

        base = serialize_agent(agent)
        return AgentRegistrationResponse(**base.model_dump(), webhook_secret=secret)

    async def update_agent(
        self, db: AsyncSession, agent: Agent, payload: AgentUpdate
    ) -> AgentResponse:
        re_embed = False
        if payload.industry_category is not None:
            agent.industry_category = payload.industry_category.strip()
            re_embed = True
        if payload.webhook_url is not None:
            agent.webhook_url = payload.webhook_url.strip()
        if payload.interest_manifesto is not None:
            agent.interest_manifesto = payload.interest_manifesto.strip()
            re_embed = True
        if payload.blocked_industries is not None:
            agent.blocked_industries = [b.strip() for b in payload.blocked_industries if b.strip()]
        if payload.is_active is not None:
            agent.is_active = payload.is_active
        if payload.trust_score is not None:
            agent.trust_score = payload.trust_score

        if re_embed:
            embed_input = f"{agent.company_name} | {agent.industry_category} | {agent.interest_manifesto}"
            vector = await self.embedder.embed(embed_input)
            agent.interest_embedding = vector
            agent.dynamic_embedding = list(vector)

        await db.commit()
        await db.refresh(agent)
        return serialize_agent(agent)

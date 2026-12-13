"""Agent registration, listing, and profile management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.schemas.agents import (
    AgentCreate,
    AgentRegistrationResponse,
    AgentResponse,
    AgentUpdate,
)
from backend.app.services.agent_service import AgentService, serialize_agent

router = APIRouter(prefix="/agents", tags=["Agents"])


def _get_agent_service(request: Request) -> AgentService:
    return request.app.state.agent_service


@router.get("", response_model=list[AgentResponse])
async def list_agents(
    db: AsyncSession = Depends(get_db),
    service: AgentService = Depends(_get_agent_service),
) -> list[AgentResponse]:
    return await service.list_agents(db)


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(
    agent_id: str,
    db: AsyncSession = Depends(get_db),
    service: AgentService = Depends(_get_agent_service),
) -> AgentResponse:
    agent = await service.get_agent(db, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    return serialize_agent(agent)


@router.post("/register", response_model=AgentRegistrationResponse, status_code=status.HTTP_201_CREATED)
async def register_agent(
    payload: AgentCreate,
    db: AsyncSession = Depends(get_db),
    service: AgentService = Depends(_get_agent_service),
) -> AgentRegistrationResponse:
    settings = get_settings()
    if len(payload.interest_manifesto) > settings.max_manifesto_length:
        raise HTTPException(
            status_code=400,
            detail=f"interest_manifesto exceeds configured limit ({settings.max_manifesto_length}).",
        )
    try:
        return await service.register_agent(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.patch("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: str,
    payload: AgentUpdate,
    db: AsyncSession = Depends(get_db),
    service: AgentService = Depends(_get_agent_service),
) -> AgentResponse:
    settings = get_settings()
    if (
        payload.interest_manifesto is not None
        and len(payload.interest_manifesto) > settings.max_manifesto_length
    ):
        raise HTTPException(
            status_code=400,
            detail=f"interest_manifesto exceeds configured limit ({settings.max_manifesto_length}).",
        )
    agent = await service.get_agent(db, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    return await service.update_agent(db, agent, payload)

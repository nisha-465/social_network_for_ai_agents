"""Aggregates all versioned API routers."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.api import agents, posts, system


def build_api_router() -> APIRouter:
    router = APIRouter()
    router.include_router(system.router)
    router.include_router(agents.router)
    router.include_router(posts.router)
    return router

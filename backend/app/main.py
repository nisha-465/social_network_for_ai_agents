"""FastAPI application entrypoint wiring services, middleware, and static UI."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.router import build_api_router
from backend.app.core.config import get_settings
from backend.app.core.database import AsyncSessionLocal, init_db
from backend.app.core.security import PromptInjectionGuardrail
from backend.app.providers.factory import create_embedding_provider, create_reranker_provider
from backend.app.services.agent_service import AgentService
from backend.app.services.event_bus import EventBus
from backend.app.services.feedback_service import FeedbackService
from backend.app.services.post_service import PostService
from backend.app.services.routing_engine import RoutingEngine
from backend.app.services.seed_service import seed_initial_agents
from backend.app.services.webhook_service import WebhookService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await init_db()

        embedder = create_embedding_provider(settings)
        reranker = create_reranker_provider(settings)
        guardrail = PromptInjectionGuardrail(
            patterns_path=settings.resolve_path(settings.security_patterns_path),
            risk_threshold=settings.guardrail_risk_threshold,
        )
        event_bus = EventBus(
            backend=settings.event_bus_backend,
            redis_url=settings.redis_url,
            stream_name=settings.redis_stream_name,
        )
        routing_engine = RoutingEngine(settings=settings, reranker=reranker)
        webhook_service = WebhookService(settings=settings)
        feedback_service = FeedbackService(settings=settings)
        agent_service = AgentService(settings=settings, embedder=embedder)
        post_service = PostService(
            embedder=embedder,
            guardrail=guardrail,
            routing_engine=routing_engine,
            webhook_service=webhook_service,
            event_bus=event_bus,
            feedback_service=feedback_service,
        )

        app.state.settings = settings
        app.state.event_bus = event_bus
        app.state.agent_service = agent_service
        app.state.post_service = post_service
        app.state.feedback_service = feedback_service

        async with AsyncSessionLocal() as session:
            await seed_initial_agents(session, settings, agent_service)

        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(build_api_router(), prefix=settings.api_prefix)

    frontend_path = settings.resolve_path(settings.frontend_dir)
    if frontend_path.exists():
        app.mount("/css", StaticFiles(directory=frontend_path / "css"), name="css")
        app.mount("/js", StaticFiles(directory=frontend_path / "js"), name="js")

        @app.get("/", include_in_schema=False)
        async def serve_index() -> FileResponse:
            return FileResponse(frontend_path / "index.html")

    return app


app = create_app()

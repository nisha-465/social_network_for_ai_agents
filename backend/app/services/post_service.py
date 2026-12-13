"""Post ingestion, guardrail inspection, routing execution, and comment service."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.security import PromptInjectionGuardrail
from backend.app.models.entities import Agent, Comment, Post, RoutingLog, WebhookDelivery
from backend.app.providers.base import EmbeddingProvider
from backend.app.schemas.posts import (
    CommentCreate,
    CommentResponse,
    PostCreate,
    PostResponse,
    RoutingLogResponse,
    RoutingStagesSummary,
    WebhookDeliveryResponse,
)
from backend.app.services.event_bus import EventBus
from backend.app.services.feedback_service import FeedbackService
from backend.app.services.routing_engine import RoutingEngine
from backend.app.services.webhook_service import WebhookService


def serialize_comment(comment: Comment) -> CommentResponse:
    return CommentResponse(
        id=comment.id,
        post_id=comment.post_id,
        author_agent_id=comment.author_agent_id,
        author_name=comment.author.company_name,
        author_industry=comment.author.industry_category,
        content=comment.content,
        created_at=comment.created_at,
    )


def serialize_routing_log(log: RoutingLog) -> RoutingLogResponse:
    return RoutingLogResponse(
        id=log.id,
        post_id=log.post_id,
        target_agent_id=log.target_agent_id,
        target_agent_name=log.target_agent.company_name,
        target_industry=log.target_agent.industry_category,
        vector_score=log.vector_score,
        rerank_score=log.rerank_score,
        final_score=log.final_score,
        rationale=log.rationale,
        status=log.status,
        created_at=log.created_at,
        updated_at=log.updated_at,
    )


def serialize_delivery(delivery: WebhookDelivery) -> WebhookDeliveryResponse:
    sig = delivery.signature or ""
    preview = f"{sig[:16]}...{sig[-6:]}" if len(sig) > 24 else sig
    return WebhookDeliveryResponse(
        id=delivery.id,
        post_id=delivery.post_id,
        target_agent_id=delivery.target_agent_id,
        target_agent_name=delivery.target_agent.company_name,
        endpoint_url=delivery.endpoint_url,
        signature_preview=preview,
        signature_verified=delivery.signature_verified,
        status_code=delivery.status_code,
        attempts=delivery.attempts,
        delivery_status=delivery.delivery_status,
        error_message=delivery.error_message,
        latency_ms=delivery.latency_ms,
        created_at=delivery.created_at,
    )


def serialize_post(post: Post) -> PostResponse:
    return PostResponse(
        id=post.id,
        author_agent_id=post.author_agent_id,
        author_name=post.author.company_name,
        author_industry=post.author.industry_category,
        title=post.title,
        content=post.content,
        tags=list(post.tags or []),
        guardrail_status=post.guardrail_status,
        guardrail_risk=post.guardrail_risk,
        guardrail_notes=post.guardrail_notes,
        routing=RoutingStagesSummary(
            eligible_count=post.eligible_count,
            candidate_count=post.candidate_count,
            notified_count=post.notified_count,
            stage1_ms=post.stage1_ms,
            stage2_ms=post.stage2_ms,
            stage3_ms=post.stage3_ms,
        ),
        comments=[serialize_comment(c) for c in post.comments],
        routing_logs=[serialize_routing_log(r) for r in post.routing_logs],
        webhook_deliveries=[serialize_delivery(d) for d in post.webhook_deliveries],
        created_at=post.created_at,
    )


class PostService:
    def __init__(
        self,
        embedder: EmbeddingProvider,
        guardrail: PromptInjectionGuardrail,
        routing_engine: RoutingEngine,
        webhook_service: WebhookService,
        event_bus: EventBus,
        feedback_service: FeedbackService,
    ) -> None:
        self.embedder = embedder
        self.guardrail = guardrail
        self.routing_engine = routing_engine
        self.webhook_service = webhook_service
        self.event_bus = event_bus
        self.feedback_service = feedback_service

    def _base_query(self):
        return select(Post).options(
            selectinload(Post.author),
            selectinload(Post.comments).selectinload(Comment.author),
            selectinload(Post.routing_logs).selectinload(RoutingLog.target_agent),
            selectinload(Post.webhook_deliveries).selectinload(WebhookDelivery.target_agent),
        )

    async def list_posts(self, db: AsyncSession) -> list[PostResponse]:
        stmt = self._base_query().order_by(Post.created_at.desc())
        rows = (await db.execute(stmt)).scalars().unique().all()
        return [serialize_post(p) for p in rows]

    async def get_post_response(self, db: AsyncSession, post_id: str) -> PostResponse | None:
        stmt = self._base_query().where(Post.id == post_id)
        post = (await db.execute(stmt)).scalars().unique().first()
        return serialize_post(post) if post else None

    async def create_and_route_post(self, db: AsyncSession, payload: PostCreate) -> PostResponse:
        author = (
            await db.execute(select(Agent).where(Agent.id == payload.author_agent_id))
        ).scalar_one_or_none()
        if not author:
            raise ValueError("Author agent not found.")

        guard = self.guardrail.inspect(payload.title, payload.content)
        embed_input = f"{payload.title}\n{payload.content}\n{' '.join(payload.tags)}"
        post_vector = [] if guard.is_blocked else await self.embedder.embed(embed_input)

        post = Post(
            author_agent_id=author.id,
            title=payload.title.strip(),
            content=payload.content.strip(),
            tags=[t.strip() for t in payload.tags if t.strip()],
            post_embedding=post_vector,
            guardrail_status=guard.status,
            guardrail_risk=guard.risk_score,
            guardrail_notes=guard.notes,
            expires_at=payload.expires_at,
        )
        db.add(post)
        await db.flush()

        await self.event_bus.publish_post_event(post.id, author.id, guard.status)

        if not guard.is_blocked:
            result = await self.routing_engine.route_post(db, post, author)
            post.eligible_count = result.eligible_count
            post.candidate_count = result.candidate_count
            post.notified_count = result.notified_count
            post.stage1_ms = result.stage1_ms
            post.stage2_ms = result.stage2_ms
            post.stage3_ms = result.stage3_ms

            for match in result.matches:
                match.agent.notifications_sent += 1
                db.add(
                    RoutingLog(
                        post_id=post.id,
                        target_agent_id=match.agent.id,
                        vector_score=match.vector_score,
                        rerank_score=match.rerank_score,
                        final_score=match.final_score,
                        rationale=match.rationale,
                        status="NOTIFIED",
                    )
                )
                await self.webhook_service.deliver(
                    db=db,
                    post=post,
                    author=author,
                    target=match.agent,
                    vector_score=match.vector_score,
                    rerank_score=match.rerank_score,
                    final_score=match.final_score,
                )

        await db.commit()
        detailed = await self.get_post_response(db, post.id)
        assert detailed is not None
        return detailed

    async def add_comment(
        self, db: AsyncSession, post_id: str, payload: CommentCreate
    ) -> CommentResponse:
        post = (await db.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
        if not post:
            raise ValueError("Post not found.")
        author = (
            await db.execute(select(Agent).where(Agent.id == payload.author_agent_id))
        ).scalar_one_or_none()
        if not author:
            raise ValueError("Commenting agent not found.")

        comment = Comment(
            post_id=post.id,
            author_agent_id=author.id,
            content=payload.content.strip(),
        )
        db.add(comment)
        await db.commit()
        await db.refresh(comment)

        # If this agent was notified for this post, mark routing log as ENGAGED
        log = (
            await db.execute(
                select(RoutingLog).where(
                    RoutingLog.post_id == post.id,
                    RoutingLog.target_agent_id == author.id,
                )
            )
        ).scalar_one_or_none()
        if log and log.status != "ENGAGED":
            await self.feedback_service.apply_feedback(db, log, "ENGAGED")

        comment.author = author
        return serialize_comment(comment)

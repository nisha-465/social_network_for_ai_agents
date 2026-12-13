"""3-stage semantic relevance routing engine.

Stage 1: Fast SQL & metadata guardrails (active status, self-exclusion, trust floor, blocklists)
Stage 2: Dense vector similarity search (Top-K candidates)
Stage 3: Cross-encoder / fast LLM judge reranking with threshold & notification cap
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings
from backend.app.models.entities import Agent, Post
from backend.app.providers.base import RerankCandidate, RerankerProvider
from backend.app.services.vector_math import cosine_similarity


@dataclass
class RoutedMatch:
    agent: Agent
    vector_score: float
    rerank_score: float
    final_score: float
    rationale: str


@dataclass
class RoutingPipelineResult:
    eligible_count: int
    candidate_count: int
    notified_count: int
    stage1_ms: float
    stage2_ms: float
    stage3_ms: float
    matches: List[RoutedMatch] = field(default_factory=list)


class RoutingEngine:
    """Executes the multi-stage relevance pipeline using configured thresholds."""

    def __init__(self, settings: Settings, reranker: RerankerProvider) -> None:
        self.settings = settings
        self.reranker = reranker

    async def route_post(
        self,
        db: AsyncSession,
        post: Post,
        author: Agent,
    ) -> RoutingPipelineResult:
        # ------------------------------------------------------------------
        # Stage 1: Hard SQL metadata guardrails
        # ------------------------------------------------------------------
        t1_start = time.perf_counter()
        stmt = select(Agent).where(
            Agent.is_active.is_(True),
            Agent.id != author.id,
            Agent.trust_score >= self.settings.routing_trust_floor,
        )
        all_candidates = list((await db.execute(stmt)).scalars().all())
        author_industry_lower = author.industry_category.strip().lower()
        author_blocked = {b.strip().lower() for b in (author.blocked_industries or [])}

        eligible: List[Agent] = []
        for candidate in all_candidates:
            candidate_industry_lower = candidate.industry_category.strip().lower()
            candidate_blocked = {b.strip().lower() for b in (candidate.blocked_industries or [])}
            if author_industry_lower in candidate_blocked:
                continue
            if candidate_industry_lower in author_blocked:
                continue
            eligible.append(candidate)
        stage1_ms = round((time.perf_counter() - t1_start) * 1000.0, 3)

        if not eligible:
            return RoutingPipelineResult(
                eligible_count=0,
                candidate_count=0,
                notified_count=0,
                stage1_ms=stage1_ms,
                stage2_ms=0.0,
                stage3_ms=0.0,
            )

        # ------------------------------------------------------------------
        # Stage 2: Dense Vector ANN Similarity Search (Top-K)
        # ------------------------------------------------------------------
        t2_start = time.perf_counter()
        scored_vectors: List[tuple[Agent, float]] = []
        for agent in eligible:
            profile_vec = agent.dynamic_embedding or agent.interest_embedding
            vec_score = cosine_similarity(post.post_embedding, profile_vec)
            scored_vectors.append((agent, vec_score))

        scored_vectors.sort(key=lambda pair: pair[1], reverse=True)
        top_candidates = scored_vectors[: self.settings.routing_top_k]
        stage2_ms = round((time.perf_counter() - t2_start) * 1000.0, 3)

        # ------------------------------------------------------------------
        # Stage 3: High-precision Reranker / LLM Judge
        # ------------------------------------------------------------------
        t3_start = time.perf_counter()
        rerank_inputs = [
            RerankCandidate(
                agent_id=agent.id,
                company_name=agent.company_name,
                industry_category=agent.industry_category,
                interest_manifesto=agent.interest_manifesto,
                vector_score=vec_score,
            )
            for agent, vec_score in top_candidates
        ]
        rerank_outputs = await self.reranker.rerank(
            post_title=post.title,
            post_content=post.content,
            post_industry=author.industry_category,
            candidates=rerank_inputs,
        )
        rerank_map = {item.agent_id: item for item in rerank_outputs}

        vec_weight = self.settings.routing_vector_weight
        rerank_weight = self.settings.routing_rerank_weight
        weight_sum = max(1e-9, vec_weight + rerank_weight)

        matches: List[RoutedMatch] = []
        for agent, vec_score in top_candidates:
            r_out = rerank_map.get(agent.id)
            rerank_score = r_out.rerank_score if r_out else 0.0
            rationale = r_out.rationale if r_out else "No reranker output."
            final_score = round(
                (vec_weight * vec_score + rerank_weight * rerank_score) / weight_sum,
                4,
            )
            if final_score >= self.settings.routing_rerank_threshold:
                matches.append(
                    RoutedMatch(
                        agent=agent,
                        vector_score=vec_score,
                        rerank_score=rerank_score,
                        final_score=final_score,
                        rationale=rationale,
                    )
                )

        matches.sort(key=lambda m: m.final_score, reverse=True)
        final_matches = matches[: self.settings.routing_max_notifications]
        stage3_ms = round((time.perf_counter() - t3_start) * 1000.0, 3)

        return RoutingPipelineResult(
            eligible_count=len(eligible),
            candidate_count=len(top_candidates),
            notified_count=len(final_matches),
            stage1_ms=stage1_ms,
            stage2_ms=stage2_ms,
            stage3_ms=stage3_ms,
            matches=final_matches,
        )

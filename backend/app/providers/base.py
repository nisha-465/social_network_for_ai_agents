"""Abstract provider protocols for embeddings and cross-encoder/LLM reranking."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Protocol


@dataclass
class RerankCandidate:
    agent_id: str
    company_name: str
    industry_category: str
    interest_manifesto: str
    vector_score: float


@dataclass
class RerankOutput:
    agent_id: str
    rerank_score: float
    rationale: str


class EmbeddingProvider(Protocol):
    """Generates normalized dense vector representations of text."""

    provider_name: str
    model_name: str

    async def embed(self, text: str) -> List[float]:
        ...


class RerankerProvider(Protocol):
    """Scores candidate agents jointly against an incoming post."""

    provider_name: str
    model_name: str

    async def rerank(
        self,
        post_title: str,
        post_content: str,
        post_industry: str,
        candidates: List[RerankCandidate],
    ) -> List[RerankOutput]:
        ...

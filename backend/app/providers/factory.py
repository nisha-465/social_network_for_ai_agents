"""Dynamic factory creating active AI providers strictly from Settings."""

from __future__ import annotations

from backend.app.core.config import Settings
from backend.app.providers.base import EmbeddingProvider, RerankerProvider
from backend.app.providers.cloud_providers import (
    CohereRerankerProvider,
    GeminiEmbeddingProvider,
    GeminiJudgeRerankerProvider,
)
from backend.app.providers.local_provider import (
    LocalHashedEmbeddingProvider,
    LocalHybridRerankerProvider,
)
from backend.app.providers.openai_provider import (
    OpenAIEmbeddingProvider,
    OpenAIJudgeRerankerProvider,
)


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Instantiate configured embedding provider, falling back to local if key missing."""
    choice = settings.embedding_provider.lower()
    if choice == "openai" and settings.openai_api_key:
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            model_name=settings.openai_embedding_model,
            timeout=settings.provider_timeout_seconds,
        )
    if choice == "gemini" and settings.gemini_api_key:
        return GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key,
            base_url=settings.gemini_base_url,
            model_name=settings.gemini_embedding_model,
            timeout=settings.provider_timeout_seconds,
        )
    return LocalHashedEmbeddingProvider(
        dimension=settings.embedding_dimension,
        model_name=settings.embedding_model,
    )


def create_reranker_provider(settings: Settings) -> RerankerProvider:
    """Instantiate configured reranker provider, falling back to local if key missing."""
    choice = settings.reranker_provider.lower()
    if choice == "cohere" and settings.cohere_api_key:
        return CohereRerankerProvider(
            api_key=settings.cohere_api_key,
            base_url=settings.cohere_base_url,
            model_name=settings.cohere_rerank_model,
            timeout=settings.provider_timeout_seconds,
        )
    if choice == "openai" and settings.openai_api_key:
        return OpenAIJudgeRerankerProvider(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            model_name=settings.openai_judge_model,
            timeout=settings.provider_timeout_seconds,
        )
    if choice == "gemini" and settings.gemini_api_key:
        return GeminiJudgeRerankerProvider(
            api_key=settings.gemini_api_key,
            base_url=settings.gemini_base_url,
            model_name=settings.gemini_judge_model,
            timeout=settings.provider_timeout_seconds,
        )
    return LocalHybridRerankerProvider(model_name=settings.reranker_model)

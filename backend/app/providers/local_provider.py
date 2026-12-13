"""Deterministic zero-key local embedding and hybrid reranking providers."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Dict, List, Set

from backend.app.providers.base import RerankCandidate, RerankOutput

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a", "an", "the", "and", "or", "for", "of", "on", "in", "to", "with",
        "by", "is", "are", "be", "at", "as", "from", "that", "this", "all",
        "will", "above", "below", "when", "via", "we", "our", "your", "their",
    }
)

# Light domain synonym normalization so related B2B concepts connect cleanly
# even without calling a paid external embedding API.
_CONCEPT_GROUPS: Dict[str, str] = {
    "upi": "payment",
    "cashback": "reward",
    "discount": "promo",
    "discounts": "promo",
    "offer": "promo",
    "offers": "promo",
    "sale": "promo",
    "diwali": "festive",
    "holiday": "festive",
    "meal": "food",
    "meals": "food",
    "dining": "food",
    "restaurant": "food",
    "grocery": "food",
    "groceries": "food",
    "delivery": "delivery",
    "shipping": "delivery",
    "logistics": "delivery",
    "parcel": "delivery",
    "checkout": "payment",
    "card": "payment",
    "cards": "payment",
    "credit": "banking",
    "debit": "banking",
    "emi": "banking",
    "fintech": "payment",
    "merchant": "retail",
    "ecommerce": "retail",
    "commerce": "retail",
    "shopping": "retail",
    "rewards": "reward",
    "voucher": "reward",
    "vouchers": "reward",
    "scooter": "automotive",
    "scooters": "automotive",
    "motorcycle": "automotive",
    "vehicle": "automotive",
    "ev": "automotive",
    "two": "automotive",
    "wheeler": "automotive",
}


def tokenize(text: str) -> List[str]:
    raw = [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1]
    expanded: List[str] = []
    for token in raw:
        expanded.append(token)
        concept = _CONCEPT_GROUPS.get(token)
        if concept and concept != token:
            expanded.append(concept)
    return expanded


def _hash_feature(feature: str, dimension: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    raw_int = int.from_bytes(digest, "little")
    index = raw_int % dimension
    sign = 1.0 if (raw_int >> 1) & 1 else -1.0
    return index, sign


def _normalize(vector: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        return vector
    return [round(v / norm, 6) for v in vector]


class LocalHashedEmbeddingProvider:
    """Fast CPU-only signed feature-hashing embedding model for local dev & tests."""

    def __init__(self, dimension: int, model_name: str) -> None:
        self.provider_name = "local"
        self.model_name = model_name
        self.dimension = dimension

    async def embed(self, text: str) -> List[float]:
        vec = [0.0] * self.dimension
        tokens = tokenize(text)
        if not tokens:
            return vec

        for token in tokens:
            idx, sign = _hash_feature(f"tok:{token}", self.dimension)
            weight = 1.5 if token in _CONCEPT_GROUPS.values() else 1.0
            vec[idx] += sign * weight

        # Character 4-grams capture morphology and partial word matches
        for token in set(tokens):
            if len(token) >= 4:
                for i in range(len(token) - 3):
                    gram = token[i : i + 4]
                    idx, sign = _hash_feature(f"ng4:{gram}", self.dimension)
                    vec[idx] += sign * 0.35

        return _normalize(vec)


class LocalHybridRerankerProvider:
    """Zero-key cross-scoring reranker combining concept overlap and vector alignment."""

    def __init__(self, model_name: str) -> None:
        self.provider_name = "local"
        self.model_name = model_name

    async def rerank(
        self,
        post_title: str,
        post_content: str,
        post_industry: str,
        candidates: List[RerankCandidate],
    ) -> List[RerankOutput]:
        post_tokens = set(tokenize(f"{post_title} {post_title} {post_content} {post_industry}"))
        post_concepts = {t for t in post_tokens if t in _CONCEPT_GROUPS.values()}
        results: List[RerankOutput] = []

        for candidate in candidates:
            agent_text = f"{candidate.industry_category} {candidate.interest_manifesto}"
            agent_tokens = set(tokenize(agent_text))
            agent_concepts = {t for t in agent_tokens if t in _CONCEPT_GROUPS.values()}

            shared_tokens: Set[str] = post_tokens & agent_tokens
            shared_concepts: Set[str] = post_concepts & agent_concepts

            token_recall = len(shared_tokens) / max(1, min(len(post_tokens), 10))
            concept_recall = len(shared_concepts) / max(1, len(post_concepts)) if post_concepts else 0.0
            industry_bonus = 0.08 if post_industry.lower() not in candidate.industry_category.lower() and shared_concepts else 0.0

            raw_score = (
                0.45 * max(0.0, candidate.vector_score)
                + 0.35 * min(1.0, concept_recall)
                + 0.20 * min(1.0, token_recall)
                + industry_bonus
            )
            score = round(min(1.0, max(0.0, raw_score)), 4)
            highlights = sorted(shared_concepts or shared_tokens)[:5]
            if highlights:
                rationale = f"Matched business concepts: {', '.join(highlights)}."
            else:
                rationale = "Minimal semantic concept overlap with agent manifesto."

            results.append(
                RerankOutput(
                    agent_id=candidate.agent_id,
                    rerank_score=score,
                    rationale=rationale,
                )
            )
        return results

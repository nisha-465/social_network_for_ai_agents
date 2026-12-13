"""Vector math utilities for cosine similarity and dynamic profile shifting."""

from __future__ import annotations

import math
from typing import List


def l2_normalize(vector: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        return [0.0 for _ in vector]
    return [round(v / norm, 6) for v in vector]


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """Compute cosine similarity clamped to [0.0, 1.0] for routing scores."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    raw = dot / (norm_a * norm_b)
    return round(max(0.0, min(1.0, raw)), 4)


def shift_preference_vector(
    current: List[float],
    signal: List[float],
    alpha: float,
    direction: float,
) -> List[float]:
    """Shift an agent's dynamic preference vector toward (+1) or away from (-1) a post.

    Implements closed-loop learning:
        v_next = normalize(v_current + direction * alpha * v_signal)
    """
    if not current:
        return l2_normalize(signal) if direction > 0 else []
    if not signal or len(current) != len(signal) or alpha <= 0.0:
        return list(current)

    updated = [c + (direction * alpha * s) for c, s in zip(current, signal)]
    return l2_normalize(updated)

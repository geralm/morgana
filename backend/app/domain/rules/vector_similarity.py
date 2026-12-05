from __future__ import annotations

import math


class VectorSimilarity:
    """Cosine similarity between embedding vectors (DL-78). Pure arithmetic on floats that are never money."""

    def cosine(self, a: list[float], b: list[float]) -> float:
        if len(a) != len(b) or not a:
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norms = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
        return dot / norms if norms else 0.0

    def nearest(self, query: list[float], candidates: list[tuple[str, list[float]]], top: int) -> list[str]:
        """The ids of the `top` most similar candidates, most similar first."""
        scored = sorted(((self.cosine(query, vector), key) for key, vector in candidates), reverse=True)
        return [key for _, key in scored[:top]]

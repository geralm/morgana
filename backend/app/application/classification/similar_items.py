from __future__ import annotations

import json
import logging

from app.application.classification.hint_book import HintBook
from app.application.operations.commands.classification import StoreHintEmbeddingsCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.domain.models.classification import Hint
from app.domain.models.enums import Actor, TriggerType
from app.domain.rules.vector_similarity import VectorSimilarity
from app.ports.llm import IEmbedder

_logger = logging.getLogger(__name__)


class SimilarItems:
    """Products the owner confirmed before that look like each new one (DL-78), as input for the agent's
    suggestion (operations.md §5). Optional: without an embeddings provider, or if it fails, nothing.

    Hint vectors are computed once and stored on the hint (`embedding_json`, with the model that made them)
    through the operations layer; a model change recomputes them."""

    TOP = 3

    def __init__(self, hints: HintBook, embedder: IEmbedder, operations: OperationsService,
                 similarity: VectorSimilarity) -> None:
        self._hints = hints
        self._embedder = embedder
        self._operations = operations
        self._similarity = similarity

    async def find(self, texts: list[str]) -> dict[int, list[Hint]]:
        """For each text (by index), the most similar confirmed products, most similar first."""
        if not texts:
            return {}
        known = await self._hints.item_hints()
        if not known.is_success or not known.value:
            return {}
        asked = await self._embedder.embed(texts)
        if not asked.is_success:
            if asked.error_details.code != "capability_unavailable":
                _logger.warning("similar_items_failed", extra={"fields": {"code": asked.error_details.code}})
            return {}
        model = asked.value.model
        vectors = await self._hint_vectors(known.value, model)
        by_id = {h.id: h for h in known.value}
        candidates = [(hint_id, vector) for hint_id, vector in vectors.items()]
        return {n: [by_id[i] for i in self._similarity.nearest(query, candidates, self.TOP)]
                for n, query in enumerate(asked.value.vectors)}

    async def _hint_vectors(self, hints: list[Hint], model: str) -> dict[str, list[float]]:
        vectors: dict[str, list[float]] = {}
        missing: list[Hint] = []
        for hint in hints:
            stored = json.loads(hint.embedding_json) if hint.embedding_json else None
            if isinstance(stored, dict) and stored.get("model") == model and isinstance(stored.get("vector"), list):
                vectors[hint.id] = stored["vector"]
            else:
                missing.append(hint)
        if missing:
            made = await self._embedder.embed([h.key_norm for h in missing])
            if made.is_success and made.value.model == model and len(made.value.vectors) == len(missing):
                fresh = {h.id: v for h, v in zip(missing, made.value.vectors)}
                vectors.update(fresh)
                stored = await self._operations.execute(StoreHintEmbeddingsCommand(embeddings={
                    hint_id: json.dumps({"model": model, "vector": [round(x, 6) for x in vector]})
                    for hint_id, vector in fresh.items()}), Context(Actor.SYSTEM, TriggerType.SYSTEM))
                if not stored.is_success:   # used for this call anyway; stored next time
                    _logger.warning("hint_embeddings_not_stored", extra={"fields": {"code": stored.error_details.code}})
        return vectors

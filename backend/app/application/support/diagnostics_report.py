from __future__ import annotations

from collections import Counter
from datetime import timedelta
from typing import Any

from app.domain.models.enums import MessageRole
from app.domain.models.filter import Filter, FilterOp
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.result import ErrorDetail, Result


class DiagnosticsReport:
    """Anonymous usage details sent with feedback only when the owner ticks the box (DL-178). Counts only, of the last
    `DAYS` days: never message text, amounts, names, dates of records or any id, so two reports cannot be linked.
    Every field is listed in docs/DIAGNOSTICS.md; a new kind of data needs a new `SCHEMA` and a new Terms version."""

    SCHEMA = 1
    DAYS = 30
    MAX_RATED = 50   # the most recent rated replies, each as numbers and keys only

    def __init__(self, units: IUnitOfWorkFactory, clock: Clock) -> None:
        self._units = units
        self._clock = clock

    async def build(self, version: str, language: str) -> Result[dict[str, Any], ErrorDetail]:
        since = self._clock.now() - timedelta(days=self.DAYS)
        recent = Filter.all().and_
        async with self._units.read() as uow:
            settings = await uow.settings.get()
            turns = await uow.turn_metrics.find(recent("at", FilterOp.GE, since))
            rated = await uow.messages.find(Filter.where(role=MessageRole.ASSISTANT)
                                            .and_("rating", FilterOp.NOT_NULL).and_("created_at", FilterOp.GE, since),
                                            order_by=["-created_at"], limit=self.MAX_RATED)
            documents = await uow.documents.find(recent("received_at", FilterOp.GE, since))
            unprocessed = await uow.unprocessed.find(recent("created_at", FilterOp.GE, since))
            cards = await uow.review_items.find(recent("created_at", FilterOp.GE, since))
        for read in (settings, turns, rated, documents, unprocessed, cards):
            if not read.is_success:
                return read.propagate()
        s = settings.value
        metrics = turns.value
        by_reply = {m.id: m for m in metrics}
        replies = rated.value
        return Result.ok({
            "schema": self.SCHEMA,
            "days": self.DAYS,
            "app": {"version": version[:20], "language": language[:10], "mode": s.mode.value if s else None},
            "providers": {name: {"provider": c.get("provider"), "model": c.get("model")}
                          for name, c in sorted((s.capabilities_json if s else {}).items()) if isinstance(c, dict)},
            "turns": {
                "total": len(metrics),
                "by_outcome": self._count(m.outcome for m in metrics),
                "failures_by_reason": self._count(m.failure_reason for m in metrics if m.failure_reason),
                "duration_ms": self._spread([m.duration_ms for m in metrics]),
                "steps": self._count(step for m in metrics for step in m.steps),
                "tokens_in": self._spread([m.tokens_in for m in metrics], total=True),
                "tokens_out": self._spread([m.tokens_out for m in metrics], total=True),
            },
            "ratings": {
                "helpful": sum(1 for r in replies if r.rating == 1),
                "not_helpful": sum(1 for r in replies if r.rating == -1),
                "not_helpful_by_reason": self._count(r.rating_reason for r in replies if r.rating_reason),
                "rated": [self._rated(r.rating, r.rating_reason, by_reply.get(r.id)) for r in replies],
            },
            "documents": {
                "total": len(documents.value),
                "by_kind": self._count(d.kind.value for d in documents.value),
                "by_type": self._count(d.document_type.value for d in documents.value if d.document_type),
                "by_status": self._count(d.processing_status.value for d in documents.value),
                "unprocessed_by_reason": self._count(u.reason_code for u in unprocessed.value),
            },
            "review": {
                "opened": len(cards.value),
                "by_kind": self._count(c.kind.value for c in cards.value),
                "by_status": self._count(c.status.value for c in cards.value),
            },
        })

    @staticmethod
    def _rated(rating: int | None, reason: str | None, metric: Any) -> dict[str, Any]:
        """One rated reply: how it went, never what it said."""
        how = {"outcome": metric.outcome, "steps": metric.steps, "duration_ms": metric.duration_ms,
               "tokens_in": metric.tokens_in, "tokens_out": metric.tokens_out, "cards": metric.cards} if metric else {}
        return {"rating": rating, "reason": reason, **how}

    @staticmethod
    def _count(values: Any) -> dict[str, int]:
        return dict(sorted(Counter(values).items()))

    @staticmethod
    def _spread(values: list[int], total: bool = False) -> dict[str, int]:
        """Median and 90th percentile (nearest rank); with `total`, the sum instead of the 90th percentile."""
        ordered = sorted(values)
        if not ordered:
            return {"total": 0, "median": 0} if total else {"median": 0, "p90": 0}
        median = ordered[(len(ordered) - 1) // 2]
        if total:
            return {"total": sum(ordered), "median": median}
        return {"median": median, "p90": ordered[min(len(ordered) - 1, -(-len(ordered) * 9 // 10) - 1)]}

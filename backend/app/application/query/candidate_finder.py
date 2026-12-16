from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from app.domain.models.enums import Lifecycle, MovementType
from app.domain.models.filter import Filter, FilterOp
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result
from app.shared.text_normalizer import TextNormalizer


@dataclass(frozen=True)
class Candidate:
    id: str
    type: str
    date: dt.date | None
    amount_minor: int | None
    merchant: str | None
    note: str | None


class CandidateFinder:
    """`find_candidates` (FR-MOV-3, agents.md §3): the movements a reference like "the last dinner" may mean.

    Active movements of the type, in the date range, whose merchant, note or item text contains the words;
    newest first. It only lists: choosing one, or asking, is the caller's (one → proceed; several → card)."""

    MAX = 10

    def __init__(self, units: IUnitOfWorkFactory, normalizer: TextNormalizer) -> None:
        self._units = units
        self._norm = normalizer

    async def find(self, text: str | None, type: MovementType | None = MovementType.EXPENSE,
                   date_from: dt.date | None = None, date_to: dt.date | None = None,
                   limit: int = 5) -> Result[list[Candidate], ErrorDetail]:
        where = Filter.where(lifecycle=Lifecycle.ACTIVE)
        if type is not None:
            where = where.and_("type", FilterOp.EQ, type)
        if date_from:
            where = where.and_("date", FilterOp.GE, date_from)
        if date_to:
            where = where.and_("date", FilterOp.LE, date_to)
        async with self._units.read() as uow:
            found = await uow.movements.find(where, order_by=["-date", "-created_at"])
            items = await uow.items.find(Filter.where(lifecycle=Lifecycle.ACTIVE)) if text else None
        if not found.is_success:
            return found.propagate()
        movements = found.value
        if text:
            if items is None or not items.is_success:
                return items  # type: ignore[return-value]
            words = self._norm.normalize(text).split()
            texts: dict[str, str] = {}
            for i in items.value:
                texts[i.movement_id] = texts.get(i.movement_id, "") + " " + self._norm.normalize(i.original_text)
            movements = [m for m in movements if all(
                w in " ".join([self._norm.normalize(m.merchant or ""), self._norm.normalize(m.note or ""),
                               texts.get(m.id, "")]) for w in words)]
        chosen = movements[:max(1, min(limit, self.MAX))]
        return Result.ok([Candidate(m.id, m.type.value, m.date, m.amount_minor, m.merchant, m.note) for m in chosen])

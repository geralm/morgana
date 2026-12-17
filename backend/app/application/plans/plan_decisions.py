from __future__ import annotations

from enum import Enum
from typing import Any

from app.application.review.review_queries import ReviewQueries
from app.domain.models.enums import PlanStatus
from app.domain.models.plan import Plan
from app.ports.read_views import IPlanReads, IReadViews
from app.shared.result import ErrorDetail, ErrorType, Result


class PlanChoice(Enum):
    AUTOMATIC = "automatic"
    PILOT = "pilot"
    REFINE = "refine"


class PlanDecisions:
    """`POST /api/plans/{id}/decide` (api.md, FR-MOD-2): the owner's choice on a plan card. The card must be the
    current version of a draft plan (OPS-4). Automatic and Pilot run it (the executor arrives with step 4); refining
    changes nothing here: the owner's words go to the assistant as an answer to the plan (DL-110)."""

    def __init__(self, units: IReadViews[IPlanReads], cards: ReviewQueries) -> None:
        self._units = units
        self._cards = cards

    async def current(self, plan_id: str, card_version: int) -> Result[Plan, ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.plans.get(plan_id)
        if not found.is_success:
            return found.propagate()
        if found.value is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Plan not found.", {"id": plan_id}))
        if found.value.version != card_version or found.value.status is not PlanStatus.DRAFT:
            card = await self._cards.card(plan_id)
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "card_outdated", "This plan changed; here is the current one.",
                {"card": card.value if card.is_success else None}))
        return Result.ok(found.value)

    async def card(self, plan_id: str) -> Result[dict[str, Any], ErrorDetail]:
        return await self._cards.card(plan_id)

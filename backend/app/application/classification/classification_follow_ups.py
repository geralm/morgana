from __future__ import annotations

from dataclasses import dataclass

from app.application.operations.handler_context import HandlerContext
from app.domain.models.category import Category
from app.domain.models.enums import CategoryKind, Lifecycle, MovementType, ReviewKind
from app.domain.models.filter import Filter, FilterOp
from app.domain.models.movement import Item, Movement
from app.domain.rules.hint_key import HintKey
from app.domain.rules.movement_validator import FollowUp
from app.shared.result import ErrorDetail, Result
from app.shared.text_normalizer import TextNormalizer


@dataclass(frozen=True)
class Unclassified:
    """A product, or a movement without products, that the write leaves without a category, with the agent's
    suggestion if it made one (DL-75)."""

    record: Item | Movement
    agent_choice: str | None = None


class ClassificationFollowUps:
    """One `classification` card per product, or per movement without products, of an expense the agent
    registers or the owner approves (FR-CLS-7, FR-REV-6, DL-76). The suggestion pre-selected on the card comes from, in order: the exact product-text hint
    (FR-CLS-5), the merchant hint for a movement without products (DL-77), the agent's choice (DL-75). Only
    active catalog entries are suggested (INV-7, DL-79). Reads hints, writes nothing: the card is a follow-up
    of the registration and resolving it runs `classify`."""

    RULE = "FR-CLS-7"

    def __init__(self, normalizer: TextNormalizer) -> None:
        self._normalizer = normalizer

    async def open(self, movement: Movement, entries: list[Unclassified],
                   hc: HandlerContext) -> Result[None, ErrorDetail]:
        if movement.type is not MovementType.EXPENSE:
            return Result.ok(None)   # the catalog classifies spending; income and transfers have no card
        if hc.is_owner and not hc.approved_proposal:
            return Result.ok(None)   # FR-CLS-7 is about what the agent registers; the owner sets categories directly
        todo = [e for e in entries if e.record.category_id is None and e.record.lifecycle is Lifecycle.ACTIVE]
        if not todo:
            return Result.ok(None)
        categories = await hc.categories()
        if not categories.is_success:
            return categories.propagate()
        usable = {c.id: c for c in categories.value.values()
                  if c.lifecycle is Lifecycle.ACTIVE and c.kind is CategoryKind.CATEGORY}
        keys = {e.record.id: self._key(e.record) for e in todo}
        hints = await self._hints([k for k in keys.values() if k is not None], usable, hc)
        if not hints.is_success:
            return hints.propagate()
        for entry in todo:
            record = entry.record
            key = keys[record.id]
            suggested, source = None, None
            if key is not None and key in hints.value:
                suggested, source = hints.value[key], "hint" if isinstance(record, Item) else "merchant_hint"
            elif entry.agent_choice in usable:
                suggested, source = entry.agent_choice, "agent"
            is_item = isinstance(record, Item)
            hc.follow_ups.append(FollowUp(ReviewKind.CLASSIFICATION, self.RULE, {
                "movement_id": movement.id, "record_type": "item" if is_item else "movement", "record_id": record.id,
                "position": record.position if is_item else None,
                "suggested_category_id": suggested, "suggestion": source}))
        return Result.ok(None)

    def _key(self, record: Item | Movement) -> HintKey | None:
        if isinstance(record, Item):
            return HintKey.of_item(record.original_text, self._normalizer)
        return HintKey.of_merchant(record.merchant, self._normalizer)

    @staticmethod
    async def _hints(keys: list[HintKey], usable: dict[str, Category],
                     hc: HandlerContext) -> Result[dict[HintKey, str], ErrorDetail]:
        if not keys:
            return Result.ok({})
        found = await hc.uow.hints.find(Filter.where(lifecycle=Lifecycle.ACTIVE)
                                        .and_("key_norm", FilterOp.IN, sorted({k.key_norm for k in keys})))
        if not found.is_success:
            return found.propagate()
        return Result.ok({HintKey(h.key_type, h.key_norm): h.category_id for h in found.value if h.category_id in usable})

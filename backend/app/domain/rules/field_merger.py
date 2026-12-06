from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.domain.models.enums import AccountSource, ValueStatus
from app.domain.models.movement import Movement


@dataclass(frozen=True)
class MergePlan:
    """What an exact-match attach changes on the existing movement (DL-69)."""

    changes: dict[str, Any] = field(default_factory=dict)       # field → new value (enum values as stored)
    add_items: bool = False
    differences: list[str] = field(default_factory=list)        # fields both have, with different values


class FieldMerger:
    """FR-DUP-3, DL-69: newly known values fill only what the existing movement lacks.

    A field is filled when it is empty or `pending` there and read here. A value already set, from any
    source, is never replaced; a different value is listed as a difference. Items are added only when the
    movement has none. A defaulted account gives way to one stated or printed (FR-EXT-6).
    """

    _FIELDS = (("date", "date_status"), ("amount_minor", "amount_status"), ("merchant", "merchant_status"))

    def merge(self, existing: Movement, existing_items: int, incoming: Movement, incoming_items: int) -> MergePlan:
        changes: dict[str, Any] = {}
        differences: list[str] = []
        for name, status in self._FIELDS:
            old, new = getattr(existing, name), getattr(incoming, name)
            new_status = getattr(incoming, status)
            if new is None or new_status is ValueStatus.PENDING:
                continue
            if old is None or getattr(existing, status) is ValueStatus.PENDING:
                changes[name] = new
                changes[status] = new_status.value if new_status else ValueStatus.CONFIRMED.value
            elif old != new:
                differences.append(name)
        if incoming.account_source is not AccountSource.DEFAULT and incoming.account_id != existing.account_id:
            if existing.account_source is AccountSource.DEFAULT:
                changes["account_id"] = incoming.account_id
                changes["account_source"] = incoming.account_source.value
            else:
                differences.append("account_id")
        return MergePlan(changes, add_items=existing_items == 0 and incoming_items > 0, differences=differences)

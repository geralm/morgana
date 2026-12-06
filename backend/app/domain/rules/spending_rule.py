from __future__ import annotations

from app.domain.models.enums import ValueStatus
from app.domain.models.movement import Item

_COUNTED = (ValueStatus.CONFIRMED, ValueStatus.USER_PROVIDED)


class SpendingRule:
    """How spending is counted (INV-2, INV-3, FR-MOV-4, data-schema.md §4, DL-84). Pure arithmetic on minor units.

    A product line counts its line total minus its linked discount. Refunds and reimbursements of a receipt are
    split over its counted lines in proportion to their amounts, leftover cents to the largest lines, so the
    parts always add up to the whole.
    """

    @staticmethod
    def counted(status: ValueStatus | None) -> bool:
        return status in _COUNTED

    def item_amount(self, item: Item) -> int | None:
        """None when the line total is missing or not confirmed: the line is pending (INV-2)."""
        if item.line_total_minor is None or not self.counted(item.line_total_status):
            return None
        return item.line_total_minor - (item.discount_minor or 0)

    @staticmethod
    def allocate(total: int, weights: list[int]) -> list[int]:
        """`total` split in proportion to `weights` (floor each share; leftover cents to the largest lines, ties to the earlier one). Sums to `total`."""
        if not weights:
            return []
        base = sum(max(w, 0) for w in weights)
        if base == 0 or total == 0:
            return [0] * len(weights)
        sign = -1 if total < 0 else 1
        whole = abs(total)
        exact = [whole * max(w, 0) for w in weights]
        shares = [e // base for e in exact]
        left = whole - sum(shares)
        order = sorted(range(len(weights)), key=lambda i: (-weights[i], i))
        for i in order[:left]:
            shares[i] += 1
        return [sign * s for s in shares]

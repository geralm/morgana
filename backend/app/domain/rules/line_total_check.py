from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


class LineTotalCheck:
    """DL-154: whether a product line's quantity × unit price agrees with its line total (in minor units, rounded
    half up; one minor unit of rounding is allowed). Only a warning for the owner: a line may differ for a reason
    (a discount, a weighed price), so nothing is refused or changed."""

    def expected(self, quantity: Decimal | None, unit_price_minor: int | None) -> int | None:
        if quantity is None or unit_price_minor is None:
            return None
        return int((quantity * unit_price_minor).quantize(Decimal(1), rounding=ROUND_HALF_UP))

    def mismatch(self, line_total_minor: int | None, quantity: Decimal | None, unit_price_minor: int | None) -> int | None:
        """The expected total when it differs from the line total by more than 1 minor unit, else None."""
        expected = self.expected(quantity, unit_price_minor)
        if expected is None or line_total_minor is None or abs(expected - line_total_minor) <= 1:
            return None
        return expected

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from fractions import Fraction
from math import floor
from typing import Any

from app.domain.models.enums import PackageSizeUnit, ValueStatus
from app.domain.models.movement import Item
from app.shared.result import ErrorDetail, ErrorType, Result

_COUNTED = (ValueStatus.CONFIRMED, ValueStatus.USER_PROVIDED)


class Basis(Enum):
    PAID_UNIT_PRICE = "paid_unit_price"
    LISTED_UNIT_PRICE = "listed_unit_price"
    PER_PACKAGE = "per_package"
    PER_KG = "per_kg"
    PER_L = "per_l"


class PriceBasis:
    """One product line's price on a basis (FR-ANA-7, operations.md §8), in minor units, rounded half up (DL-86).

    - paid_unit_price (default): (line total − linked discount) ÷ quantity. No quantity printed counts as 1;
      a printed but unread quantity is pending (DL-85).
    - listed_unit_price: the printed unit price; for a line without a quantity, its line total before discount.
    - per_package: paid unit price ÷ pieces in the pack, for packs sized in `unit` (DL-90).
    - per_kg / per_l: paid unit price ÷ the package size in kg or litres.

    A failure's code says why the line is left out: `pending` (an unread value, INV-2) or a missing-data reason.
    """

    _KG = {PackageSizeUnit.G: Fraction(1, 1000), PackageSizeUnit.KG: Fraction(1)}
    _L = {PackageSizeUnit.ML: Fraction(1, 1000), PackageSizeUnit.L: Fraction(1)}

    def price(self, item: Item, basis: Basis) -> Result[int, ErrorDetail]:
        quantity = self._quantity(item)
        if not quantity.is_success:
            return quantity.propagate()
        if basis is Basis.LISTED_UNIT_PRICE:
            if item.unit_price_minor is not None and item.unit_price_status in _COUNTED:
                return Result.ok(item.unit_price_minor)
            if item.unit_price_status is ValueStatus.PENDING:
                return self._out("pending", "unit_price")
            if item.quantity is None and item.line_total_minor is not None and item.line_total_status in _COUNTED:
                return Result.ok(item.line_total_minor)
            return self._out("unit_price_missing", "unit_price")
        if item.line_total_minor is None or item.line_total_status not in _COUNTED:
            return self._out("pending", "line_total")
        paid = Fraction(item.line_total_minor - (item.discount_minor or 0)) / quantity.value
        if basis is Basis.PAID_UNIT_PRICE:
            return Result.ok(self._round(paid))
        if item.package_size_value is None or item.package_size_unit is None or item.package_size_value <= 0:
            return self._out("package_size_missing", "package_size")
        size = Fraction(item.package_size_value)
        if basis is Basis.PER_PACKAGE:
            if item.package_size_unit is not PackageSizeUnit.UNIT:
                return self._out("package_not_in_pieces", "package_size")
            return Result.ok(self._round(paid / size))
        scale = (self._KG if basis is Basis.PER_KG else self._L).get(item.package_size_unit)
        if scale is None:
            return self._out("package_unit_mismatch", "package_size")
        return Result.ok(self._round(paid / (size * scale)))

    def _quantity(self, item: Item) -> Result[Fraction, ErrorDetail]:
        if item.quantity is None:
            if item.quantity_status is ValueStatus.PENDING:
                return self._out("pending", "quantity")
            return Result.ok(Fraction(1))                                   # DL-85: not printed → 1
        if item.quantity_status is not None and item.quantity_status not in _COUNTED:
            return self._out("pending", "quantity")
        if item.quantity <= 0:
            return self._out("quantity_invalid", "quantity")
        return Result.ok(Fraction(Decimal(item.quantity)))

    @staticmethod
    def _round(value: Fraction) -> int:
        return floor(value + Fraction(1, 2)) if value >= 0 else -floor(-value + Fraction(1, 2))

    @staticmethod
    def _out(code: str, field: str) -> Result[Any, ErrorDetail]:   # a failure, for any price or quantity
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(code, "Not computable on this basis.", {"field": field}))

from __future__ import annotations

from decimal import Decimal

from app.domain.models.enums import PackageSizeUnit
from app.domain.models.movement import Item
from app.domain.rules.price_basis import Basis


class PriceComparability:
    """DL-153: two purchases of one product are compared only like for like, on a basis chosen from what both
    receipts printed, so a bigger pack or a weighed line never reads as a price change:

    - both sized by weight (g, kg) → price per kg; both by volume (ml, l) → per litre; both in pieces → per piece;
    - neither sized → price per unit paid, but only when both quantities are whole numbers or both are not
      (a fraction such as 0.52 is a weighed line, a whole number a pack);
    - anything else (one sized and one not, weight against volume) → not comparable (`None`)."""

    _WEIGHT = (PackageSizeUnit.G, PackageSizeUnit.KG)
    _VOLUME = (PackageSizeUnit.ML, PackageSizeUnit.L)

    def basis(self, earlier: Item, later: Item) -> Basis | None:
        a, b = self._size_kind(earlier), self._size_kind(later)
        if a != b:
            return None
        if a == "weight":
            return Basis.PER_KG
        if a == "volume":
            return Basis.PER_L
        if a == "pieces":
            return Basis.PER_PACKAGE
        return Basis.PAID_UNIT_PRICE if self._weighed(earlier) == self._weighed(later) else None

    def _size_kind(self, item: Item) -> str:
        if item.package_size_value is None or item.package_size_unit is None or item.package_size_value <= 0:
            return "none"
        if item.package_size_unit in self._WEIGHT:
            return "weight"
        if item.package_size_unit in self._VOLUME:
            return "volume"
        return "pieces"

    @staticmethod
    def _weighed(item: Item) -> bool:
        return item.quantity is not None and Decimal(item.quantity) != Decimal(item.quantity).to_integral_value()

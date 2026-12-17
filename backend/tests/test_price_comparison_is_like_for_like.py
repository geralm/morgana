"""DL-153, FR-ANA-7, FR-ANA-4: two purchases of a product are compared only like for like. A bigger pack is compared
per kg (so paying more for more is not a rise), a weighed line is never compared with a pack, weight never with
volume, and the latest purchase is compared with the most recent earlier one that is comparable. Real store and
query engine."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from conftest import TODAY

from app.application.operations.commands.movements import NewItem
from app.domain.models.enums import PackageSizeUnit, ValueStatus

C = ValueStatus.CONFIRMED


def _buy(harness, weeks_ago: int, text: str, total: int, quantity: str | None = None, size: str | None = None,
         unit: PackageSizeUnit | None = None) -> None:
    item = NewItem(original_text=text, line_total_minor=total, line_total_status=C,
                   quantity=Decimal(quantity) if quantity else None, quantity_status=C if quantity else None,
                   package_size_value=Decimal(size) if size else None, package_size_unit=unit)
    found = harness.register(harness.OWNER, total, TODAY - timedelta(weeks=weeks_ago), items=[item],
                             merchant=f"Shop {text} {weeks_ago}", merchant_status=C)
    assert found.is_success and found.value.details["matching"]["registered"] == 1


def _compare(harness, name: str, texts: list[str]) -> dict:
    found = harness.sync(harness.container.query_engine.compare_prices([(name, texts, None)]))
    assert found.is_success, found
    [row] = found.value.rows
    return row


def test_bigger_pack_is_compared_per_kg(harness):
    _buy(harness, 2, "YOGUR GRIEGO 500G", 250, "1", "500", PackageSizeUnit.G)   # 500 per kg
    _buy(harness, 1, "YOGUR GRIEGO 1KG", 450, "1", "1", PackageSizeUnit.KG)     # 450 per kg: paid more, cheaper
    row = _compare(harness, "Greek yogurt", ["YOGUR GRIEGO 500G", "YOGUR GRIEGO 1KG"])
    assert (row["status"], row["basis"], row["before_minor"], row["last_minor"]) == ("down", "per_kg", 500, 450)
    assert row["change_percent"] == "-10.0"


def test_weighed_line_is_not_compared_with_a_pack(harness):
    _buy(harness, 2, "PLATANO", 104, "0.52")    # weighed: 0.52 kg, no size printed
    _buy(harness, 1, "PLATANO", 199, "1")       # a pack, no size printed
    row = _compare(harness, "Bananas", ["PLATANO"])
    assert row["status"] == "not_comparable" and "basis" not in row


def test_weight_is_not_compared_with_volume(harness):
    _buy(harness, 2, "YOGUR BEBER", 300, "1", "500", PackageSizeUnit.G)
    _buy(harness, 1, "YOGUR BEBER", 320, "1", "500", PackageSizeUnit.ML)
    assert _compare(harness, "Drinking yogurt", ["YOGUR BEBER"])["status"] == "not_comparable"


def test_latest_is_compared_with_the_last_comparable_purchase(harness):
    _buy(harness, 3, "CAFE 250G", 300, "1", "250", PackageSizeUnit.G)   # 1200 per kg
    _buy(harness, 2, "CAFE", 280, "1")                                  # no size: not comparable with the latest
    _buy(harness, 1, "CAFE 500G", 660, "1", "500", PackageSizeUnit.G)   # 1320 per kg
    row = _compare(harness, "Coffee", ["CAFE 250G", "CAFE", "CAFE 500G"])
    assert (row["status"], row["basis"], row["before_minor"], row["last_minor"]) == ("up", "per_kg", 1200, 1320)
    assert row["before_text"] == "CAFE 250G"


def test_price_changes_never_show_a_not_comparable_pair(harness):
    _buy(harness, 2, "PLATANO", 104, "0.52")
    _buy(harness, 1, "PLATANO", 199, "1")
    _buy(harness, 2, "LECHE 1L", 99, "1", "1", PackageSizeUnit.L)
    _buy(harness, 1, "LECHE 1L", 109, "1", "1", PackageSizeUnit.L)
    found = harness.sync(harness.container.query_engine.price_changes()).value
    assert [(r["key"], r["status"], r["basis"]) for r in found.rows] == [("LECHE 1L", "up", "per_l")]
    assert found.totals["not_comparable"] == 1

"""Price history on every basis (FR-ANA-7, operations.md §8, DL-85, DL-86, DL-90): lines lacking what a basis
needs are left out and counted, never guessed (rule 4)."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from conftest import TODAY

from app.application.operations.commands.movements import NewItem
from app.domain.models.enums import PackageSizeUnit, ValueStatus

C, P = ValueStatus.CONFIRMED, ValueStatus.PENDING
EXPECTED = {   # basis: (prices oldest first, pending, missing data by reason)
    "paid_unit_price": ([501, 300, 240, 100], 1, {}),
    "listed_unit_price": ([520, 300, 100], 1, {"unit_price_missing": 1}),
    "per_package": ([50], 1, {"package_not_in_pieces": 2, "package_size_missing": 1}),
    "per_kg": ([2002], 1, {"package_unit_mismatch": 2, "package_size_missing": 1}),
    "per_l": ([160], 1, {"package_unit_mismatch": 2, "package_size_missing": 1}),
}


def _buy(harness, weeks_ago: int, item: NewItem) -> None:
    """One purchase per shop, weeks apart, so the duplicate check (FR-DUP) has nothing to hold back."""
    amount = item.line_total_minor - (item.discount_minor or 0)
    found = harness.register(harness.OWNER, amount, TODAY - timedelta(weeks=weeks_ago), items=[item],
                             merchant=f"Shop {weeks_ago}", merchant_status=ValueStatus.CONFIRMED)
    assert found.is_success and found.value.details["matching"]["registered"] == 1


@pytest.mark.parametrize("basis", EXPECTED)
def test_each_basis_prices_what_it_can_and_counts_the_rest(harness, basis):
    # 1001 for 2 → 500.5, rounded half up to 501 (DL-86); 250 g → 2002 per kg; a printed unit price 520
    _buy(harness, 5, NewItem(original_text="QUESO", quantity=Decimal(2), quantity_status=C, unit_price_minor=520,
                             unit_price_status=C, line_total_minor=1001, line_total_status=C,
                             package_size_value=Decimal(250), package_size_unit=PackageSizeUnit.G))
    # no quantity printed counts as 1 (DL-85); a pack of 6 pieces → 50 per piece (DL-90)
    _buy(harness, 4, NewItem(original_text="QUESO", line_total_minor=300, line_total_status=C,
                             package_size_value=Decimal(6), package_size_unit=PackageSizeUnit.UNIT))
    # a printed but unread quantity: pending on every basis
    _buy(harness, 3, NewItem(original_text="QUESO", quantity_status=P, line_total_minor=199, line_total_status=C))
    # 260 − 20 linked discount = 240 for 1; 1.5 l → 160 per litre; a quantity but no unit price printed
    _buy(harness, 2, NewItem(original_text="QUESO", quantity=Decimal(1), quantity_status=C, line_total_minor=260,
                             line_total_status=C, discount_minor=20, package_size_value=Decimal("1.5"),
                             package_size_unit=PackageSizeUnit.L))
    # nothing but the line total
    _buy(harness, 1, NewItem(original_text="QUESO", line_total_minor=100, line_total_status=C))

    found = harness.sync(harness.container.query_engine.price_history(basis, "QUESO")).value
    prices, pending, missing = EXPECTED[basis]
    assert found.basis == basis
    assert [r["price_minor"] for r in found.rows] == prices
    assert found.excluded_pending["count"] == pending
    assert found.excluded_missing_data["count"] == sum(missing.values())
    assert found.excluded_missing_data.get("reasons", {}) == missing


def test_a_similar_name_is_not_the_product(harness):
    _buy(harness, 1, NewItem(original_text="QUESO TIERNO", line_total_minor=100, line_total_status=C))
    found = harness.sync(harness.container.query_engine.price_history("paid_unit_price", "queso"))
    assert not found.is_success and found.error_details.code == "not_found"
    assert found.error_details.details["texts_containing_it"] == ["QUESO TIERNO"]

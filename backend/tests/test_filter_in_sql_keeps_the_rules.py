"""ports.md, DL-33: a domain `Filter` means the same in SQL as in Python. Empty values: `EQ None` matches them,
`NE x` keeps them, an order comparison never matches them, `IN` matches them only when it lists None. Order: empty
values last ascending and first descending; ties keep creation order; limit and offset after ordering."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.domain.models.enums import MovementType
from app.domain.models.filter import Filter, FilterOp
from tests.conftest import TODAY


def _ids(harness, where: Filter, order_by: list[str] | None = None, limit: int | None = None,  # type: ignore[no-untyped-def]
         offset: int = 0) -> list[str]:
    async def read() -> Any:
        async with harness.container.unit_of_work_factory.read() as uow:
            return await uow.movements.find(where, order_by=order_by, limit=limit, offset=offset)
    found = harness.sync(read())
    assert found.is_success
    return [m.id for m in found.value]


def test_filter_in_sql_keeps_the_rules(harness) -> None:  # type: ignore[no-untyped-def]
    def add(weeks_ago: int, amount: int | None, merchant: str | None) -> str:
        # Weeks apart, so the duplicate check never holds a movement back for a card.
        registered = harness.register(harness.OWNER, amount, TODAY - timedelta(weeks=weeks_ago), merchant=merchant)
        return registered.value.created_ids[0]

    lidl, empty, mercadona, no_shop = add(1, 1000, "Lidl"), add(3, None, None), add(5, 500, "Mercadona"), \
        add(7, 1000, None)
    every = sorted([lidl, empty, mercadona, no_shop])
    where = Filter.all()

    assert _ids(harness, where) == every                                                       # by id
    assert _ids(harness, Filter.where(merchant=None)) == sorted([empty, no_shop])
    assert _ids(harness, where.and_("merchant", FilterOp.NE, "Lidl")) == sorted([empty, mercadona, no_shop])
    assert _ids(harness, where.and_("merchant", FilterOp.IS_NULL)) == sorted([empty, no_shop])
    assert _ids(harness, where.and_("merchant", FilterOp.NOT_NULL)) == sorted([lidl, mercadona])
    assert _ids(harness, where.and_("amount_minor", FilterOp.LT, 1000)) == [mercadona]
    assert _ids(harness, where.and_("amount_minor", FilterOp.GE, 1000)) == sorted([lidl, no_shop])
    assert _ids(harness, where.and_("amount_minor", FilterOp.GT, None)) == []
    assert _ids(harness, where.and_("merchant", FilterOp.IN, ["Lidl", None])) == sorted([lidl, empty, no_shop])
    assert _ids(harness, where.and_("merchant", FilterOp.IN, [])) == []
    assert _ids(harness, where.and_("type", FilterOp.EQ, MovementType.EXPENSE)) == every       # enums by value

    assert _ids(harness, where, order_by=["amount_minor"]) == [mercadona, lidl, no_shop, empty]
    assert _ids(harness, where, order_by=["-amount_minor"]) == [empty, lidl, no_shop, mercadona]
    assert _ids(harness, where, order_by=["amount_minor"], limit=2, offset=1) == [lidl, no_shop]
    assert _ids(harness, where, order_by=["amount_minor"], offset=3) == [empty]

"""NFR-3: a write is all or nothing. A unit of work left without `commit()`, one left by an exception, and an operation
that fails part-way leave no row behind and do not move the data version. Real operations layer and SQLite store."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.commands.movements import EditFieldsCommand, NewMovement, RegisterMovementsCommand
from app.domain.models.account import Account
from app.domain.models.enums import AccountCreatedBy, AccountKind, MovementType, ValueStatus
from tests.conftest import TODAY

NOW = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)


def _account(name: str) -> Account:
    return Account(id=f"account-{name}", name=name, kind=AccountKind.BANK, created_by=AccountCreatedBy.USER,
                   created_at=NOW, updated_at=NOW)


def _version(harness) -> int:  # type: ignore[no-untyped-def]
    async def read() -> int:
        async with harness.container.unit_of_work_factory.read() as uow:
            return (await uow.meta.get()).value.data_version
    return harness.sync(read())


def test_unit_of_work_without_commit_leaves_no_row(harness) -> None:  # type: ignore[no-untyped-def]
    before = _version(harness)

    async def write_and_leave() -> None:
        async with harness.container.unit_of_work_factory.begin() as uow:
            assert (await uow.accounts.add(_account("Left"))).is_success
            assert (await uow.accounts.get("account-Left")).value is not None   # it sees its own write

    harness.sync(write_and_leave())

    assert harness.get("accounts", "account-Left") is None
    assert _version(harness) == before


def test_unit_of_work_left_by_an_exception_leaves_no_row(harness) -> None:  # type: ignore[no-untyped-def]
    before = _version(harness)

    async def write_and_fail() -> None:
        async with harness.container.unit_of_work_factory.begin() as uow:
            assert (await uow.accounts.add(_account("Broken"))).is_success
            raise RuntimeError("fails before commit")

    with pytest.raises(RuntimeError):
        harness.sync(write_and_fail())

    assert harness.get("accounts", "account-Broken") is None
    assert _version(harness) == before
    assert harness.register(harness.OWNER).is_success   # the store is usable afterwards


def test_operation_failing_part_way_leaves_no_row(harness) -> None:  # type: ignore[no-untyped-def]
    before, movements = _version(harness), len(harness.rows("movements"))
    movement = NewMovement(type=MovementType.EXPENSE, date=TODAY, date_status=ValueStatus.CONFIRMED, amount_minor=700,
                           amount_status=ValueStatus.CONFIRMED)
    failed = harness.execute(BulkCommand(label="Half", commands=[
        RegisterMovementsCommand(movements=[movement]),                                   # written first
        EditFieldsCommand(record_type="movement", record_id="no-such-movement", changes={"note": "x"}),   # fails
    ]), harness.OWNER)

    assert not failed.is_success
    assert len(harness.rows("movements")) == movements
    assert _version(harness) == before

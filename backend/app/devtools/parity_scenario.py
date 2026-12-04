from __future__ import annotations

import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.commands.catalog import (
    CreateAccountCommand,
    CreateCategoryCommand,
    InitializeInstanceCommand,
    UpdateSettingsCommand,
)
from app.application.operations.commands.movements import (
    EditFieldsCommand,
    LinkCommand,
    NewItem,
    NewMovement,
    NewReceiptDiscount,
    RegisterMovementsCommand,
    RestoreCommand,
    SetTypeCommand,
    SoftDeleteCommand,
    UnlinkCommand,
)
from app.application.operations.commands.undo import RevertRecordCommand, UndoGroupCommand
from app.application.operations.context import Context
from app.config.bootstrap_config import BootstrapConfig
from app.domain.models.enums import (
    AccountKind,
    Actor,
    CategoryKind,
    LinkKind,
    Mode,
    MovementType,
    PersistenceKind,
    TriggerType,
    ValueStatus,
)
from app.domain.models.filter import Filter
from app.main import Container
from app.shared.clock import FixedClock
from app.shared.id_generator import SequentialIdGenerator

_USER = Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD)
_AGENT = Context(Actor.AGENT, TriggerType.MESSAGE, "message-1")
_REPOSITORIES = ["accounts", "categories", "documents", "evidence", "movements", "items", "receipt_discounts",
                 "links", "item_tags", "movement_tags", "equivalences", "equivalence_members", "hints",
                 "review_items", "unprocessed", "plans", "audit", "operation_groups", "messages"]


class ParityScenario:
    """Runs one fixed sequence of commands on a fresh CSV store and a fresh SQLite store and
    compares every table row by row (Epic 1 Done-when, DL-25). Ids and time are made repeatable."""

    async def run(self) -> dict[str, Any]:
        dumps = {}
        steps: dict[str, list[str]] = {}
        for persistence in ("csv", "sqlite"):
            container = self._container(persistence)
            steps[persistence] = await self._play(container)
            dumps[persistence] = await self._dump(container)
        tables = sorted(set(dumps["csv"]) | set(dumps["sqlite"]))
        differing = [t for t in tables if dumps["csv"].get(t) != dumps["sqlite"].get(t)]
        return {
            "identical": not differing and steps["csv"] == steps["sqlite"],
            "rows_per_table": {t: len(dumps["csv"].get(t, [])) for t in tables},
            "differing_tables": differing,
            "steps": steps["csv"],
        }

    def _container(self, persistence: str) -> Container:
        directory = Path(tempfile.mkdtemp(prefix=f"parity-{persistence}-"))
        (directory / "data").mkdir()   # as /app/data in the image
        config = BootstrapConfig.from_env({"APP_DATA_DIR": str(directory / "data"),
                                           "APP_FILES_DIR": str(directory / "files")})
        container = Container(config.value, clock=FixedClock(datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)),
                              id_generator=SequentialIdGenerator())
        container.instance_store.choose_and_open(PersistenceKind(persistence))
        return container

    async def _play(self, c: Container) -> list[str]:
        log: list[str] = []
        ops = c.operations

        async def do(label: str, command: Any, ctx: Context) -> Any:
            result = await ops.execute(command, ctx)
            log.append(f"{label}: " + (result.value.status.value if result.is_success else f"FAIL {result.error_details.code}"))
            return result.value if result.is_success else None

        def expense(amount: int | None, day: date, **extra: Any) -> NewMovement:
            return NewMovement(type=MovementType.EXPENSE, date=day, date_status=ValueStatus.CONFIRMED,
                               amount_minor=amount,
                               amount_status=ValueStatus.CONFIRMED if amount else ValueStatus.PENDING, **extra)

        persistence = c.instance_store.chosen().value or PersistenceKind.CSV
        await do("init", InitializeInstanceCommand(persistence=persistence), Context(Actor.SYSTEM, TriggerType.SYSTEM))
        await do("pilot agent proposal", RegisterMovementsCommand(movements=[expense(1200, date(2026, 12, 3))]), _AGENT)
        await do("settings", UpdateSettingsCommand(mode=Mode.AUTOMATIC, home_currency="EUR"), _USER)
        cash = await do("account Cash", CreateAccountCommand(account_name="Cash", kind=AccountKind.CASH), _USER)
        await do("agent account proposal", CreateAccountCommand(account_name="Card", kind=AccountKind.CARD), _AGENT)
        food = await do("category Food", CreateCategoryCommand(category_name="Food"), _USER)
        tag = await do("tag work", CreateCategoryCommand(category_name="work", kind=CategoryKind.TAG), _USER)
        receipt = await do("receipt with items", RegisterMovementsCommand(movements=[expense(
            1350, date(2026, 12, 2), merchant="SUPER 4111 1111 1111 1234", merchant_status=ValueStatus.CONFIRMED,
            items=[NewItem(original_text="LECHE 1L", line_total_minor=900, line_total_status=ValueStatus.CONFIRMED,
                           discount_minor=50, category_id=food.created_ids[0], tag_ids=[tag.created_ids[0]]),
                   NewItem(original_text="PAN", line_total_minor=None, line_total_status=ValueStatus.PENDING)],
            receipt_discounts=[NewReceiptDiscount(amount_minor=100, original_text="DTO")])]), _USER)
        dinner = await do("agent dinner", RegisterMovementsCommand(movements=[expense(4000, date(2026, 12, 1))]), _AGENT)
        await do("agent future date", RegisterMovementsCommand(movements=[expense(500, date(2027, 1, 1))]), _AGENT)
        await do("pending amount", RegisterMovementsCommand(movements=[expense(None, date(2026, 11, 30))]), _AGENT)
        refund = await do("reimbursement", RegisterMovementsCommand(movements=[NewMovement(
            type=MovementType.REIMBURSEMENT, date=date(2026, 12, 2), date_status=ValueStatus.CONFIRMED,
            amount_minor=2000, amount_status=ValueStatus.CONFIRMED)]), _USER)
        link = await do("link", LinkCommand(kind=LinkKind.REIMBURSEMENT_OF, from_movement_id=refund.created_ids[0],
                                            to_movement_id=dinner.created_ids[0]), _USER)
        await do("edit amount", EditFieldsCommand(record_type="movement", record_id=dinner.created_ids[0],
                                                  changes={"amount_minor": 4200}), _AGENT)
        atm = await do("atm", RegisterMovementsCommand(movements=[expense(10000, date(2026, 12, 4))]), _USER)
        await do("set transfer", SetTypeCommand(movement_id=atm.created_ids[0], type=MovementType.TRANSFER,
                                                counter_account_id=cash.created_ids[0]), _USER)
        deleted = await do("bulk delete", BulkCommand(label="Delete December", commands=[SoftDeleteCommand(
            movement_ids=[dinner.created_ids[0], receipt.created_ids[0]])]), _AGENT)
        await do("undo bulk", UndoGroupCommand(group_id=deleted.group_id), _USER)
        await do("revert dinner", RevertRecordCommand(record_type="movement", record_id=dinner.created_ids[0],
                                                      to_version=1), _USER)
        await do("unlink", UnlinkCommand(link_id=link.created_ids[0]), _USER)
        await do("delete atm", SoftDeleteCommand(movement_ids=[atm.created_ids[0]]), _USER)
        await do("restore atm", RestoreCommand(movement_ids=[atm.created_ids[0]]), _USER)
        await do("planning", UpdateSettingsCommand(mode=Mode.PLANNING), _USER)
        await do("planning agent write", SoftDeleteCommand(movement_ids=[atm.created_ids[0]]), _AGENT)
        return log

    async def _dump(self, c: Container) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        async with c.unit_of_work_factory.read() as uow:
            for name in _REPOSITORIES:
                rows = await getattr(uow, name).find(Filter.all(), order_by=["id"])
                out[name] = [c.codec.to_dict(r) for r in rows.value]
            out["settings"] = [c.codec.to_dict((await uow.settings.get()).value)]
            out["meta"] = [c.codec.to_dict((await uow.meta.get()).value)]
        # `persistence` is the one value that must differ, in settings and in their audit snapshots.
        for row in out["settings"]:
            row.pop("persistence")
        for entry in out["audit"]:
            if entry["record_type"] == "settings":
                for snapshot in (entry["before_json"], entry["after_json"]):
                    if snapshot:
                        snapshot.pop("persistence", None)
        return out

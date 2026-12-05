"""Shared test harness (DL-36): a fresh store in a temporary folder, fixed clock, real wiring."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.commands.movements import NewItem, NewMovement, RegisterMovementsCommand
from app.application.operations.context import Context
from app.config.bootstrap_config import BootstrapConfig
from app.domain.models.enums import Actor, Mode, MovementType, PersistenceKind, TriggerType, ValueStatus
from app.domain.models.filter import Filter
from app.main import Container
from app.shared.clock import FixedClock

TODAY = date(2026, 12, 4)


class Harness:
    """Runs commands through the real OperationsService and reads the store back."""

    OWNER = Context(Actor.USER_CHAT, TriggerType.MESSAGE, "owner-message")
    AGENT = Context(Actor.AGENT, TriggerType.MESSAGE, "agent-message")
    TABLES = ("movements", "items", "links", "accounts", "categories", "review_items", "audit", "operation_groups")

    def __init__(self, directory: Path, persistence: str) -> None:
        (directory / "data").mkdir()
        config = BootstrapConfig.from_env({"APP_DATA_DIR": str(directory / "data"),
                                           "APP_FILES_DIR": str(directory / "files")})
        self.container = Container(config.value, clock=FixedClock(datetime(2026, 12, 4, 10, tzinfo=timezone.utc)))
        kind = self.container.instance_store.choose_and_open(PersistenceKind(persistence)).value
        assert self.sync(self.container.instance_initializer.ensure_initialized(kind)).is_success

    def sync(self, awaitable: Any) -> Any:
        return asyncio.run(awaitable)

    def execute(self, command: Any, ctx: Context) -> Any:
        return self.sync(self.container.operations.execute(command, ctx))

    def set_mode(self, mode: Mode) -> None:
        assert self.execute(UpdateSettingsCommand(mode=mode), self.OWNER).is_success

    def register(self, ctx: Context, amount: int | None = 1000, day: date = TODAY,
                 type: MovementType = MovementType.EXPENSE, **extra: Any) -> Any:
        movement = NewMovement(type=type, date=day, date_status=ValueStatus.CONFIRMED, amount_minor=amount,
                               amount_status=ValueStatus.PENDING if amount is None else ValueStatus.CONFIRMED, **extra)
        return self.execute(RegisterMovementsCommand(movements=[movement]), ctx)

    def seed_catalog(self) -> None:
        """The standard catalog, as setup seeds it (DL-74)."""
        assert self.sync(self.container.catalog_seeder.ensure_seeded()).is_success

    def category_id(self, name: str) -> str:
        return next(c.id for c in self.rows("categories") if c.name == name)

    def receipt(self, ctx: Context, texts: list[str], merchant: str = "Mercadona", day: date = TODAY) -> Any:
        """An expense with one 1.00 product per text."""
        items = [NewItem(original_text=t, line_total_minor=100, line_total_status=ValueStatus.CONFIRMED) for t in texts]
        return self.register(ctx, amount=100 * len(texts), day=day, merchant=merchant,
                             merchant_status=ValueStatus.CONFIRMED, items=items)

    def items_of(self, movement_id: str) -> list[Any]:
        return sorted((i for i in self.rows("items") if i.movement_id == movement_id), key=lambda i: i.position)

    def get(self, repository: str, id: str) -> Any:
        async def read() -> Any:
            async with self.container.unit_of_work_factory.read() as uow:
                return (await getattr(uow, repository).get(id)).value
        return self.sync(read())

    def rows(self, repository: str) -> list[Any]:
        async def read() -> list[Any]:
            async with self.container.unit_of_work_factory.read() as uow:
                return (await getattr(uow, repository).find(Filter.all())).value
        return self.sync(read())

    def snapshot(self, ignore: frozenset[str] = frozenset()) -> dict[str, list[dict[str, Any]]]:
        codec = self.container.codec
        return {t: [{k: v for k, v in codec.to_dict(r).items() if k not in ignore} for r in self.rows(t)]
                for t in self.TABLES}


@pytest.fixture(params=["csv", "sqlite"])
def harness(request: pytest.FixtureRequest, tmp_path: Path) -> Harness:
    return Harness(tmp_path, request.param)


class ApiHarness:
    """The real app from `create_app` over HTTP (FastAPI TestClient), in a temporary data folder (DL-36)."""

    PASSWORD = "correct horse 42"

    def __init__(self, directory: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from fastapi.testclient import TestClient

        from app.main import create_app

        self.data_dir = directory / "data"
        self.data_dir.mkdir()
        monkeypatch.setenv("APP_DATA_DIR", str(self.data_dir))
        monkeypatch.setenv("APP_FILES_DIR", str(directory / "files"))
        monkeypatch.setenv("APP_LOG_LEVEL", "INFO")
        self.app = create_app()
        self._client_type = TestClient
        self.client = self.new_client()

    def new_client(self) -> Any:
        """A separate browser: its own cookie jar."""
        return self._client_type(self.app, base_url="http://testserver")

    def setup_owner(self, persistence: str) -> None:
        response = self.client.post("/api/setup/owner", json={
            "password": self.PASSWORD, "persistence": persistence, "home_currency": "EUR",
            "timezone": "Europe/Madrid"})
        assert response.status_code == 201, response.text

    def login(self, client: Any, password: str | None = None) -> Any:
        return client.post("/api/auth/login", json={"password": password or self.PASSWORD})


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ApiHarness:
    return ApiHarness(tmp_path, monkeypatch)

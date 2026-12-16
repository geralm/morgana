from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from app.application.catalog.catalog_seeder import CatalogSeeder
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.context import Context
from app.application.operations.instance_initializer import InstanceInitializer
from app.application.operations.operations_service import OperationsService
from app.domain.models.access import Owner
from app.domain.models.enums import Actor, PersistenceKind, TriggerType
from app.domain.models.filter import Filter
from app.ports.instance import IInstanceStore
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.security import IPasswordHasher
from app.shared.clock import Clock
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.id_generator import IdGenerator
from app.shared.language_catalog import LanguageCatalog
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.timezone_catalog import TimezoneCatalog


@dataclass(frozen=True)
class SetupStatus:
    """`GET /setup/status` (api.md)."""

    owner_exists: bool
    capabilities_configured: list[str] = field(default_factory=list)
    persistence: PersistenceKind | None = None


@dataclass(frozen=True)
class OwnerSetup:
    """The first setup screen: password, store, and the currency and time zone prefilled from the browser (DL-38)."""

    password: str
    persistence: PersistenceKind
    home_currency: str
    timezone: str | None = None
    language: str = "en"   # from the browser (DL-48)


class SetupService:
    """Instance setup (A22, architecture.md §4, DL-37).

    `create_owner` records the store choice, opens it, seeds settings and "Main", applies the
    currency, time zone and language, seeds the standard catalog, then creates the owner last, so a failure part-way can be retried.
    """

    MIN_PASSWORD_LENGTH = 8   # DL-44

    def __init__(self, instance: IInstanceStore, units: IUnitOfWorkFactory, initializer: InstanceInitializer,
                 seeder: CatalogSeeder, operations: OperationsService, hasher: IPasswordHasher, currencies: CurrencyCatalog,
                 timezones: TimezoneCatalog, clock: Clock, ids: IdGenerator) -> None:
        self._instance = instance
        self._units = units
        self._initializer = initializer
        self._seeder = seeder
        self._operations = operations
        self._hasher = hasher
        self._currencies = currencies
        self._timezones = timezones
        self._clock = clock
        self._ids = ids
        self._lock = asyncio.Lock()
        self._complete = False

    async def status(self) -> Result[SetupStatus, ErrorDetail]:
        chosen = self._instance.chosen()
        if not chosen.is_success:
            return chosen.propagate()
        if not self._instance.is_open():
            return Result.ok(SetupStatus(owner_exists=False, persistence=chosen.value))
        async with self._units.read() as uow:
            owners = await uow.owner.find(Filter.all())
            settings = await uow.settings.get()
        if not owners.is_success:
            return owners.propagate()
        if not settings.is_success:
            return settings.propagate()
        configured = sorted(name for name, config in (settings.value.capabilities_json if settings.value else {}).items()
                            if isinstance(config, dict) and config.get("provider"))
        return Result.ok(SetupStatus(owner_exists=bool(owners.value), capabilities_configured=configured,
                                     persistence=chosen.value))

    async def is_complete(self) -> bool:
        """True once the owner exists (cached: setup cannot be undone short of deleting the data)."""
        if not self._complete:
            status = await self.status()
            self._complete = status.is_success and status.value.owner_exists
        return self._complete

    def forget(self) -> None:
        """After the account purge (DL-152): setup is asked again from the (now empty) instance."""
        self._complete = False

    async def create_owner(self, request: OwnerSetup) -> Result[SetupStatus, ErrorDetail]:
        invalid = self._validate(request)
        if invalid is not None:
            return invalid
        async with self._lock:
            if await self.is_complete():
                return Result.fail(ErrorType.CONFLICT, ErrorDetail("already_set_up", "The instance is already set up."))
            opened = self._instance.choose_and_open(request.persistence)
            if not opened.is_success:
                return opened.propagate()
            seeded = await self._initializer.ensure_initialized(opened.value)
            if not seeded.is_success:
                return seeded.propagate()
            settings = await self._operations.execute(
                UpdateSettingsCommand(home_currency=request.home_currency, timezone=request.timezone,
                                      language=LanguageCatalog().from_browser(request.language)),
                Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD))
            if not settings.is_success:
                return settings.propagate()
            catalog = await self._seeder.ensure_seeded()   # in the language just chosen (DL-74)
            if not catalog.is_success:
                return catalog.propagate()
            password_hash = await asyncio.to_thread(self._hasher.hash, request.password)
            async with self._units.begin() as uow:   # DL-41: not financial data, not audited
                added = await uow.owner.add(Owner(id=self._ids.new_id(), password_hash=password_hash,
                                                  created_at=self._clock.now()))
                if not added.is_success:
                    return added.propagate()
                committed = await uow.commit()
                if not committed.is_success:
                    return committed.propagate()
            self._complete = True
        return await self.status()

    def _validate(self, request: OwnerSetup) -> Result[SetupStatus, ErrorDetail] | None:
        problems: dict[str, str] = {}
        if len(request.password) < self.MIN_PASSWORD_LENGTH or not request.password.strip():
            problems["password"] = f"at least {self.MIN_PASSWORD_LENGTH} characters"
        if not self._currencies.is_known(request.home_currency):
            problems["home_currency"] = "unknown currency"
        if request.timezone is not None and not self._timezones.is_known(request.timezone):
            problems["timezone"] = "unknown time zone"
        if not problems:
            return None
        return Result.fail(ErrorType.VALIDATION_ERROR,
                           ErrorDetail("invalid_input", "Some setup fields are not valid.", {"fields": problems}))

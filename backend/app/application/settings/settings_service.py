from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.application.settings.capabilities_service import CapabilitiesService, CapabilityInput, CapabilityView
from app.domain.models.enums import Actor, Capability, Lifecycle, Mode, PersistenceKind, StorageKind, TriggerType
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class AccountOption:
    id: str
    name: str
    kind: str


@dataclass(frozen=True)
class SettingsView:
    """`GET /settings` (api.md). Keys only masked (AD-10); store and storage are read-only (architecture.md §3)."""

    mode: Mode
    default_account_id: str | None
    accounts: list[AccountOption]
    home_currency: str | None
    timezone: str | None
    language: str
    ocr_languages: str
    persistence: PersistenceKind
    storage: StorageKind
    debug_tracing_until: datetime | None
    records_exist: bool                  # drives the FR-SET-3 warning
    capabilities: list[CapabilityView] = field(default_factory=list)


@dataclass(frozen=True)
class SettingsChange:
    """`PATCH /settings`: fields left None are not changed."""

    mode: Mode | None = None
    default_account_id: str | None = None
    home_currency: str | None = None
    confirm_currency_change: bool = False
    timezone: str | None = None
    language: str | None = None
    ocr_languages: str | None = None
    debug_tracing: bool | None = None
    capabilities: dict[Capability, CapabilityInput | None] | None = None


class SettingsService:
    """Owner settings from the Settings screen and the chat header's mode switcher (FR-SET-2).

    Writes go through the operations layer as `user_dashboard`. Changing the home currency while
    movements exist needs `confirm_currency_change`: amounts are never converted (FR-SET-3).
    """

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService,
                 capabilities: CapabilitiesService, clock: Clock) -> None:
        self._units = units
        self._operations = operations
        self._capabilities = capabilities
        self._clock = clock

    async def view(self) -> Result[SettingsView, ErrorDetail]:
        async with self._units.read() as uow:
            settings = await uow.settings.get()
            accounts = await uow.accounts.find(Filter.where(lifecycle=Lifecycle.ACTIVE), order_by=["name"])
            movements = await uow.movements.find(Filter.where(lifecycle=Lifecycle.ACTIVE), limit=1)
        for found in (settings, accounts, movements):
            if not found.is_success:
                return found.propagate()
        s = settings.value
        if s is None:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("setup_required", "Finish setting up the app first."))
        capabilities = await self._capabilities.view()
        if not capabilities.is_success:
            return capabilities.propagate()
        tracing = s.debug_tracing_until if s.debug_tracing_until and s.debug_tracing_until > self._clock.now() else None
        return Result.ok(SettingsView(
            mode=s.mode, default_account_id=s.default_account_id,
            accounts=[AccountOption(a.id, a.name, a.kind.value) for a in accounts.value],
            home_currency=s.home_currency, timezone=s.timezone, language=s.language,
            ocr_languages=s.ocr_languages,
            persistence=s.persistence, storage=s.storage, debug_tracing_until=tracing,
            records_exist=bool(movements.value), capabilities=capabilities.value))

    async def update(self, change: SettingsChange) -> Result[SettingsView, ErrorDetail]:
        current = await self.view()
        if not current.is_success:
            return current.propagate()
        currency = change.home_currency.strip().upper() if change.home_currency else None
        if (currency and currency != current.value.home_currency and current.value.records_exist
                and not change.confirm_currency_change):
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "confirmation_required",
                "Existing amounts keep their values and are not converted to the new currency.",
                {"setting": "home_currency", "from": current.value.home_currency, "to": currency}))
        if change.capabilities:
            configured = await self._capabilities.configure(change.capabilities)
            if not configured.is_success:
                return configured.propagate()
        command = UpdateSettingsCommand(mode=change.mode, default_account_id=change.default_account_id,
                                        home_currency=currency, timezone=change.timezone, language=change.language,
                                        ocr_languages=change.ocr_languages, debug_tracing=change.debug_tracing)
        saved = await self._operations.execute(command, Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD))
        if not saved.is_success:
            return saved.propagate()
        return await self.view()

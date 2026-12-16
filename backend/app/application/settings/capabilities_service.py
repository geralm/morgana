from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, Capability, ProviderKind, TriggerType
from app.ports.llm import IModelCatalog, ModelOption
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.secrets import ISecretStore
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class CapabilityInput:
    """One capability's provider (setup and Settings, AD-6, AD-10). `api_key=None` keeps the stored key.

    Prices are per million tokens in the home currency; empty = no cost estimate (DL-39).
    """

    provider: ProviderKind
    model: str
    endpoint: str | None = None
    api_key: str | None = None
    price_in_per_million: Decimal | None = None
    price_out_per_million: Decimal | None = None


@dataclass(frozen=True)
class CapabilityView:
    """What the API shows: the key only masked (AD-10)."""

    capability: Capability
    provider: ProviderKind
    model: str
    endpoint: str | None
    api_key_masked: str | None
    price_in_per_million: str | None
    price_out_per_million: str | None


class CapabilitiesService:
    """Configures providers per capability.

    The key goes to `ISecretStore` under `capability.<name>`; settings keep provider, model,
    endpoint, the secret's name and prices in micros (DL-39, DL-41), so no key reaches the audit.
    A capability set to None is removed and becomes disabled (A22).
    """

    MICROS = Decimal(1_000_000)
    MODEL_MAX = 100

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService, secrets: ISecretStore,
                 catalog: IModelCatalog) -> None:
        self._units = units
        self._operations = operations
        self._secrets = secrets
        self._catalog = catalog

    async def models(self, capability: Capability, provider: ProviderKind, api_key: str | None,
                     endpoint: str | None) -> Result[list[ModelOption], ErrorDetail]:
        """The models the provider lists for the key just typed or, when none was typed, the capability's saved key
        (DL-143). A saved key is only sent to the provider it was saved for, and for a local server only to the same
        endpoint; it never goes back to the browser (AD-10)."""
        if provider is ProviderKind.LOCAL and (not endpoint or not endpoint.startswith(("http://", "https://"))):
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "A local provider needs an http(s) endpoint.", {"fields": {"endpoint": "required"}}))
        key = api_key.strip() if api_key and api_key.strip() else None
        if key is None:
            current = await self._current()
            if not current.is_success:
                return current.propagate()
            saved = current.value.get(capability.value) or {}
            same = saved.get("provider") == provider.value and (
                provider is not ProviderKind.LOCAL or (saved.get("endpoint") or "") == endpoint.strip())
            if same and saved.get("secret_name"):
                stored = await self._secrets.get(saved["secret_name"])
                if not stored.is_success:
                    return stored.propagate()
                key = stored.value
        if key is None and provider is not ProviderKind.LOCAL:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "Type the API key to list the models.", {"fields": {"api_key": "required"}}))
        return await self._catalog.models(provider, key, endpoint.strip() if endpoint else None)

    async def view(self) -> Result[list[CapabilityView], ErrorDetail]:
        current = await self._current()
        if not current.is_success:
            return current.propagate()
        views: list[CapabilityView] = []
        for capability in Capability:
            config = current.value.get(capability.value)
            if not config:
                continue
            masked = await self._secrets.masked(config["secret_name"]) if config.get("secret_name") else Result.ok(None)
            if not masked.is_success:
                return masked.propagate()
            views.append(CapabilityView(capability, ProviderKind(config["provider"]), config["model"],
                                        config.get("endpoint"), masked.value, self._price(config.get("price_in_micros")),
                                        self._price(config.get("price_out_micros"))))
        return Result.ok(views)

    async def configure(self, updates: dict[Capability, CapabilityInput | None]) -> Result[list[CapabilityView], ErrorDetail]:
        current = await self._current()
        if not current.is_success:
            return current.propagate()
        configs = dict(current.value)
        removed: list[str] = []
        problems: dict[str, str] = {}
        for capability, update in updates.items():
            name = capability.value
            if update is None:
                if name in configs:
                    removed.append(configs.pop(name).get("secret_name") or "")
                continue
            problem = await self._problem(capability, update)
            if problem:
                problems[name] = problem
                continue
            configs[name] = self._config(capability, update)
        if problems:
            return Result.fail(ErrorType.VALIDATION_ERROR,
                               ErrorDetail("invalid_input", "Some providers are not valid.", {"fields": problems}))
        for capability, update in updates.items():
            if update is not None and update.api_key:
                stored = await self._secrets.set(self._secret_name(capability), update.api_key.strip())
                if not stored.is_success:
                    return stored.propagate()
        saved = await self._operations.execute(UpdateSettingsCommand(capabilities=configs),
                                               Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD))
        if not saved.is_success:
            return saved.propagate()
        for secret_name in filter(None, removed):
            await self._secrets.delete(secret_name)
        return await self.view()

    async def _current(self) -> Result[dict[str, Any], ErrorDetail]:
        async with self._units.read() as uow:
            settings = await uow.settings.get()
        if not settings.is_success:
            return settings.propagate()
        if settings.value is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("setup_required", "Finish setting up the app first."))
        return Result.ok(dict(settings.value.capabilities_json))

    async def _problem(self, capability: Capability, update: CapabilityInput) -> str | None:
        if not update.model.strip() or len(update.model) > self.MODEL_MAX:
            return "model is required"
        if capability is Capability.EMBEDDINGS and update.provider is ProviderKind.ANTHROPIC:
            return "Anthropic offers no embeddings: choose OpenAI or a local endpoint"   # DL-78
        if capability is Capability.TRANSCRIPTION and update.provider is ProviderKind.ANTHROPIC:
            return "Anthropic offers no speech-to-text: choose OpenAI or a local endpoint"   # DL-97
        if update.provider is ProviderKind.LOCAL:
            if not update.endpoint or not update.endpoint.startswith(("http://", "https://")):
                return "a local provider needs an http(s) endpoint"
        elif not update.api_key:
            existing = await self._secrets.get(self._secret_name(capability))
            if not existing.is_success or not existing.value:
                return "an API key is required"
        for price in (update.price_in_per_million, update.price_out_per_million):
            if price is not None and (price < 0 or (price * self.MICROS) != (price * self.MICROS).to_integral_value()):
                return "prices are positive numbers with at most 6 decimals"
        return None

    def _config(self, capability: Capability, update: CapabilityInput) -> dict[str, Any]:
        keeps_key = update.provider is not ProviderKind.LOCAL or bool(update.api_key)
        return {
            "provider": update.provider.value,
            "model": update.model.strip(),
            "endpoint": update.endpoint.strip() if update.provider is ProviderKind.LOCAL and update.endpoint else None,
            "secret_name": self._secret_name(capability) if keeps_key else None,
            "price_in_micros": self._micros(update.price_in_per_million),
            "price_out_micros": self._micros(update.price_out_per_million),
        }

    def _micros(self, price: Decimal | None) -> int | None:
        return None if price is None else int(price * self.MICROS)

    def _price(self, micros: int | None) -> str | None:
        # Plain notation: normalize() alone turns 10 into "1E+1".
        return None if micros is None else format((Decimal(micros) / self.MICROS).normalize(), "f")

    @staticmethod
    def _secret_name(capability: Capability) -> str:
        return f"capability.{capability.value}"

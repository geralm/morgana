from __future__ import annotations

from fastapi import Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.controllers.setup_controller import CapabilitiesBody
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.settings_schemas import SettingsView, UsageSummary
from app.application.settings.settings_service import SettingsChange, SettingsService
from app.application.settings.usage_report import UsageReport
from app.domain.models.enums import Mode
from app.shared.clock import Clock


class SettingsPatchBody(BaseModel):
    mode: Mode | None = None
    default_account_id: str | None = Field(default=None, max_length=64)
    home_currency: str | None = Field(default=None, min_length=3, max_length=3)
    confirm_currency_change: bool = False
    timezone: str | None = Field(default=None, max_length=64)
    language: str | None = Field(default=None, max_length=8)
    ocr_languages: str | None = Field(default=None, max_length=80)
    debug_tracing: bool | None = None
    capabilities: CapabilitiesBody | None = None


class SettingsController:
    """`GET/PATCH /api/settings`, `GET /api/settings/usage?month=` (api.md, FR-SET-2, AD-21)."""

    def __init__(self, settings: SettingsService, usage: UsageReport, clock: Clock, mapper: ResultHttpMapper) -> None:
        self._settings = settings
        self._usage = usage
        self._clock = clock
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/settings", tags=["settings"])
        self.router.add_api_route("", self.get, methods=["GET"], response_model=SettingsView)
        self.router.add_api_route("", self.patch, methods=["PATCH"], response_model=SettingsView)
        self.router.add_api_route("/usage", self.usage, methods=["GET"], response_model=UsageSummary)

    async def get(self) -> JSONResponse:
        return self._mapper.to_response(await self._settings.view())

    async def patch(self, body: SettingsPatchBody) -> JSONResponse:
        capabilities = body.capabilities.to_inputs() if body.capabilities is not None else None
        change = SettingsChange(
            mode=body.mode, default_account_id=body.default_account_id, home_currency=body.home_currency,
            confirm_currency_change=body.confirm_currency_change, timezone=body.timezone, language=body.language,
            ocr_languages=body.ocr_languages, debug_tracing=body.debug_tracing, capabilities=capabilities)
        return self._mapper.to_response(await self._settings.update(change))

    async def usage(self, month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$")) -> JSONResponse:
        return self._mapper.to_response(await self._usage.month(month or self._clock.now().strftime("%Y-%m")))

from __future__ import annotations

from typing import Literal

from app.api.schemas.api_model import ApiModel
from app.api.schemas.setup_schemas import CapabilityName, CapabilityView


class AccountOption(ApiModel):
    id: str
    name: str
    kind: str


class SettingsView(ApiModel):
    mode: Literal["planning", "pilot", "automatic"]
    default_account_id: str | None
    accounts: list[AccountOption]
    home_currency: str | None
    timezone: str | None
    language: Literal["en", "es"]
    ocr_languages: str
    storage: str
    debug_tracing_until: str | None
    records_exist: bool
    capabilities: list[CapabilityView]


class CapabilityUsage(ApiModel):
    capability: CapabilityName
    calls: int
    tokens_in: int
    tokens_out: int
    cost_estimate_micros: int | None
    calls_without_price: int


class UsageSummary(ApiModel):
    """`GET /settings/usage?month=YYYY-MM`: cost in millionths of `currency` (DL-39)."""

    month: str
    currency: str | None
    capabilities: list[CapabilityUsage]

from __future__ import annotations

from typing import Literal

from app.api.schemas.api_model import ApiModel

CapabilityName = Literal["agent", "vision", "transcription", "embeddings"]
ProviderName = Literal["openai", "anthropic", "local"]


class CurrencyList(ApiModel):
    """DL-180: the currency codes setup accepts, for the setup screen's currency selector."""

    currencies: list[str]


class SetupStatus(ApiModel):
    owner_exists: bool
    capabilities_configured: list[CapabilityName]


class CapabilityView(ApiModel):
    """One configured capability; the key only masked (AD-10)."""

    capability: CapabilityName
    provider: ProviderName
    model: str
    endpoint: str | None
    api_key_masked: str | None
    price_in_per_million: str | None
    price_out_per_million: str | None


class ModelOption(ApiModel):
    """One model the provider lists for the key (DL-143); `accepts_images` only as the provider says (DL-144)."""

    id: str
    accepts_images: bool | None
    recommended: bool   # DL-184: preselected, labelled "we suggest this model"


class ModelList(ApiModel):
    models: list[ModelOption]

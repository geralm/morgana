from __future__ import annotations

from app.domain.models.enums import ProviderKind


class RecommendedModels:
    """The model Morgana suggests per provider (DL-184): preselected when the provider lists it for the owner's key,
    so setup works without knowing model names. The owner can still choose any model. A local server has none."""

    _BY_PROVIDER = {ProviderKind.OPENAI: "gpt-6-sol", ProviderKind.ANTHROPIC: "claude-sonnet-5-5"}

    def is_recommended(self, provider: ProviderKind, model_id: str) -> bool:
        return self._BY_PROVIDER.get(provider) == model_id

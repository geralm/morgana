from __future__ import annotations

import dataclasses
import logging
from typing import Any

from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from app.adapters.llm.provider_gate import ProviderGate
from app.adapters.llm.recommended_models import RecommendedModels
from app.domain.models.enums import ProviderKind
from app.ports.llm import ModelOption
from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app.llm")


class ProviderModelCatalog:
    """`IModelCatalog` (DL-143): `GET /v1/models` of OpenAI or a local OpenAI-compatible server, or Anthropic's model
    list. Whether a model accepts images comes only from what the provider says (DL-144): Anthropic's
    `capabilities.image_input`; for a local server, fields some servers add (`capabilities`, `input_modalities`,
    `architecture.input_modalities`, `modalities`, `type: "vlm"`). OpenAI says nothing, so None. Interactive: a short
    timeout and no retries; inside the provider gate (DL-138). Provider exceptions become a failed Result (rule 14);
    the key is never logged (AD-10, AD-21)."""

    TIMEOUT_SECONDS = 20
    REJECTED = frozenset({"AuthenticationError", "PermissionDeniedError"})

    def __init__(self, gate: ProviderGate) -> None:
        self._gate = gate
        self._recommended = RecommendedModels()

    async def models(self, provider: ProviderKind, api_key: str | None,
                     endpoint: str | None) -> Result[list[ModelOption], ErrorDetail]:
        try:
            async with self._gate.slot():
                found = await (self._anthropic(api_key) if provider is ProviderKind.ANTHROPIC
                               else self._openai_compatible(api_key, endpoint))
        except Exception as error:   # any provider or network failure: a Result, never an exception (rule 14)
            rejected = any(c.__name__ in self.REJECTED for c in type(error).__mro__)
            _logger.warning("model_list_failed", extra={"fields": {"provider": provider.value,
                                                                   "error": type(error).__name__}})
            if rejected:
                # a validation error, not 401: a 401 means "logged out" to the app
                return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                    "provider_key_rejected", "The provider did not accept this API key.",
                    {"fields": {"api_key": "rejected"}}))
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
                "models_unavailable", "The provider's model list could not be loaded. Type the model name instead.",
                {"retryable": ProviderGate.retryable(error)}))
        return Result.ok(sorted((dataclasses.replace(m, recommended=self._recommended.is_recommended(provider, m.id))
                                 for m in found), key=lambda m: m.id))

    async def _openai_compatible(self, api_key: str | None, endpoint: str | None) -> list[ModelOption]:
        client = AsyncOpenAI(api_key=api_key or "not-needed", base_url=endpoint or None,
                             timeout=self.TIMEOUT_SECONDS, max_retries=0)
        try:
            return [ModelOption(m.id, self._accepts_images(m.model_extra or {})) async for m in client.models.list()]
        finally:
            await client.close()

    async def _anthropic(self, api_key: str | None) -> list[ModelOption]:
        client = AsyncAnthropic(api_key=api_key, timeout=self.TIMEOUT_SECONDS, max_retries=0)
        try:
            out: list[ModelOption] = []
            async for m in client.models.list(limit=100):
                image = m.capabilities.image_input if m.capabilities else None
                out.append(ModelOption(m.id, image.supported if image else None))
            return out
        finally:
            await client.close()

    def _accepts_images(self, extra: dict[str, Any]) -> bool | None:
        """What a local server says about image input, or None when it says nothing."""
        said: list[bool] = []
        capabilities = extra.get("capabilities")
        if isinstance(capabilities, list):
            said.append(any(str(c).lower() in ("vision", "image", "images", "image_input") for c in capabilities))
        elif isinstance(capabilities, dict):
            value = capabilities.get("vision", capabilities.get("image_input"))
            if isinstance(value, dict):
                value = value.get("supported")
            if isinstance(value, bool):
                said.append(value)
        architecture = extra.get("architecture")
        for modalities in (extra.get("input_modalities"), extra.get("modalities"),
                           architecture.get("input_modalities") if isinstance(architecture, dict) else None):
            if isinstance(modalities, list):
                said.append("image" in [str(x).lower() for x in modalities])
        if isinstance(extra.get("type"), str) and extra["type"] in ("vlm", "llm"):
            said.append(extra["type"] == "vlm")
        return any(said) if said else None

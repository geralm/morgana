from __future__ import annotations

import base64
import logging
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from app.adapters.llm.provider_gate import GatedChatModel, ProviderGate
from app.adapters.llm.usage_recorder import ProviderIdentity
from app.domain.models.enums import Capability
from app.ports.llm import ContentPart
from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app.llm")


class LangChainAgentLLM:
    """`IAgentLLM` over a LangChain chat model (OpenAI, Anthropic or an OpenAI-compatible local server).

    Provider errors become `provider_failure` (502) with the error type only: their messages can
    echo the request (AD-21, conventions.md §2).
    """

    def __init__(self, model: BaseChatModel, who: ProviderIdentity, gate: ProviderGate) -> None:
        self._model = model
        self._who = who
        self._gate = gate

    def chat_model(self) -> Result[Any, ErrorDetail]:
        return Result.ok(GatedChatModel(self._model, self._gate))

    async def structured(self, system: str, content: list[ContentPart],
                         schema: type[BaseModel]) -> Result[BaseModel, ErrorDetail]:
        parts: list[str | dict[str, Any]] = []
        for part in content:
            if part.text is not None:
                parts.append({"type": "text", "text": part.text})
            elif part.image is not None:
                parts.append({"type": "image", "base64": base64.b64encode(part.image).decode(),
                              "mime_type": part.mime_type or "image/jpeg"})
        try:
            async with self._gate.slot():
                result = await self._model.with_structured_output(schema).ainvoke(
                    [SystemMessage(content=system), HumanMessage(content=parts)])
        except Exception as error:  # noqa: BLE001 — any provider/library error must not cross the port
            return ProviderFailure.from_error(self._who, error)
        if not isinstance(result, schema):
            return ProviderFailure.from_error(self._who, TypeError("unexpected structured output"))
        return Result.ok(result)


class LangChainVisionLLM:
    """`IVisionLLM` over a LangChain chat model that accepts images (AD-20)."""

    def __init__(self, model: BaseChatModel, who: ProviderIdentity, gate: ProviderGate) -> None:
        self._llm = LangChainAgentLLM(model, who, gate)

    def available(self) -> bool:
        return True

    async def extract(self, image: bytes, mime_type: str, schema: type[BaseModel],
                      instructions: str) -> Result[BaseModel, ErrorDetail]:
        return await self._llm.structured(instructions, [ContentPart(image=image, mime_type=mime_type)], schema)


class ProviderFailure:
    """Turns a provider exception into a content-free failed Result and log line. `details.retryable` is true when
    the provider did not answer (timeout, rate limit, connection, server error): trying later can succeed, so the
    input is retried automatically (DL-139). Any other error (a bad key, a refused request) is not."""

    RETRYABLE = frozenset({"APITimeoutError", "APIConnectionError", "RateLimitError", "InternalServerError",
                           "OverloadedError", "ServiceUnavailableError", "TimeoutException", "TimeoutError",
                           "ConnectError", "ReadTimeout", "ConnectTimeout", "RemoteProtocolError"})

    @classmethod
    def from_error(cls, who: ProviderIdentity, error: BaseException) -> Result[Any, ErrorDetail]:
        retryable = any(c.__name__ in cls.RETRYABLE for c in type(error).__mro__)
        _logger.warning("llm_call_failed", extra={"fields": {
            "capability": who.capability.value, "provider": who.provider, "model": who.model,
            "error_type": type(error).__name__, "retryable": retryable}})
        return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
            "provider_failure", "The AI provider did not answer. Try again in a moment.",
            {"capability": who.capability.value, "provider": who.provider, "retryable": retryable}))


class DisabledCapability:
    """A capability with no provider (ports.md, A22): every call returns `capability_unavailable` (424)."""

    MESSAGES = {
        Capability.AGENT: "The assistant has no AI provider yet. Add one in Settings → Providers.",
        Capability.VISION: "Photos can't be read yet: no image provider is set in Settings → Providers.",
        Capability.TRANSCRIPTION: "Voice notes can't be transcribed yet: no provider is set in Settings → Providers.",
        Capability.EMBEDDINGS: "No embeddings provider is set in Settings → Providers.",
    }

    def __init__(self, capability: Capability) -> None:
        self._capability = capability

    def chat_model(self) -> Result[Any, ErrorDetail]:
        return self._unavailable()

    async def structured(self, system: str, content: list[ContentPart],
                         schema: type[BaseModel]) -> Result[BaseModel, ErrorDetail]:
        return self._unavailable()

    def available(self) -> bool:
        return False

    async def extract(self, image: bytes, mime_type: str, schema: type[BaseModel],
                      instructions: str) -> Result[BaseModel, ErrorDetail]:
        return self._unavailable()

    async def transcribe(self, audio: bytes, mime_type: str, language_hint: str | None) -> Result[Any, ErrorDetail]:
        return self._unavailable()

    def _unavailable(self) -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
            "capability_unavailable", self.MESSAGES[self._capability], {"capability": self._capability.value}))

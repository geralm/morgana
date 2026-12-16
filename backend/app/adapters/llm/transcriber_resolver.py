from __future__ import annotations

from app.adapters.llm.chat_model_factory import ChatModelFactory
from app.adapters.llm.langchain_agent_llm import DisabledCapability
from app.adapters.llm.openai.openai_transcriber import OpenAICompatibleTranscriber
from app.adapters.llm.usage_recorder import UsageRecorder
from app.domain.models.enums import Capability, ProviderKind
from app.ports.llm import ITranscriber
from app.shared.result import ErrorDetail, Result


class TranscriberResolver:
    """`ITranscriberResolver`: the `transcription` provider, built per voice note (AD-6). OpenAI or local; no
    provider, or one without speech-to-text (Anthropic), → `DisabledCapability` (A22)."""

    def __init__(self, models: ChatModelFactory, recorder: UsageRecorder) -> None:
        self._models = models
        self._recorder = recorder

    async def resolve(self) -> Result[ITranscriber, ErrorDetail]:
        found = await self._models.provider(Capability.TRANSCRIPTION)
        if not found.is_success:
            return found.propagate()
        if found.value is None or found.value[0] not in (ProviderKind.OPENAI, ProviderKind.LOCAL):
            return Result.ok(DisabledCapability(Capability.TRANSCRIPTION))
        provider, who, endpoint, key, _callbacks = found.value
        return Result.ok(OpenAICompatibleTranscriber(who, key, endpoint if provider is ProviderKind.LOCAL else None,
                                                     self._recorder, self._models.gate))

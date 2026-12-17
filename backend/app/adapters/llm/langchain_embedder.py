from __future__ import annotations

import time

from langchain_openai import OpenAIEmbeddings

from app.adapters.llm.chat_model_factory import ChatModelFactory
from app.adapters.llm.langchain_agent_llm import ProviderFailure
from app.adapters.llm.provider_gate import ProviderGate
from app.adapters.llm.usage_recorder import UsageRecorder
from app.domain.models.enums import Capability, ProviderKind
from app.ports.llm import Embeddings
from app.shared.result import ErrorDetail, ErrorType, Result


class LangChainEmbedder:
    """`IEmbedder` (ports.md, AD-6, DL-78): OpenAI or any OpenAI-compatible endpoint, through
    `langchain-openai`. Built per call from current settings, so a Settings change applies at once.
    Unconfigured → `capability_unavailable`. Errors never cross the port (conventions.md §2)."""

    MESSAGE = "No embeddings provider is set in Settings → Providers."

    def __init__(self, models: ChatModelFactory, recorder: UsageRecorder) -> None:
        self._models = models
        self._recorder = recorder

    async def embed(self, texts: list[str]) -> Result[Embeddings, ErrorDetail]:
        resolved = await self._models.provider(Capability.EMBEDDINGS)
        if not resolved.is_success:
            return resolved.propagate()
        if resolved.value is None or resolved.value[0] is ProviderKind.ANTHROPIC:   # Anthropic has no embeddings
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "capability_unavailable", self.MESSAGE, {"capability": Capability.EMBEDDINGS.value}))
        provider, who, endpoint, key, _ = resolved.value
        if not texts:
            return Result.ok(Embeddings(who.model, []))
        # No tokenizer download (offline instances): texts are sent as they are (short product lines).
        client = OpenAIEmbeddings(model=who.model, api_key=key or "not-needed",   # type: ignore[arg-type]
                                  base_url=endpoint if provider is ProviderKind.LOCAL else None,
                                  check_embedding_ctx_length=False, timeout=ProviderGate.TIMEOUT_SECONDS,
                                  max_retries=ProviderGate.MAX_RETRIES)
        started = time.monotonic()
        try:
            async with self._models.gate.slot():
                vectors = await client.aembed_documents(texts)
        except Exception as error:  # noqa: BLE001 — any provider/library error must not cross the port
            return ProviderFailure.from_error(who, error)
        # The embeddings API reports no token counts through LangChain: the call is recorded with 0 tokens.
        await self._recorder.record(who, 0, 0, int((time.monotonic() - started) * 1000))
        return Result.ok(Embeddings(who.model, [list(map(float, v)) for v in vectors]))

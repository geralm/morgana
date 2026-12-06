from __future__ import annotations

import time
from datetime import datetime
from typing import Any
from uuid import UUID

from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.messages import BaseMessage
from langchain_core.outputs import LLMResult

from app.adapters.llm.debug_tracer import DebugTracer
from app.adapters.llm.usage_recorder import ProviderIdentity, UsageRecorder


class LlmCallbacks(AsyncCallbackHandler):
    """Attached to every chat model: records usage per call and, while tracing is on, the
    prompt and the reply (AD-21). Never logs content."""

    def __init__(self, who: ProviderIdentity, recorder: UsageRecorder, tracer: DebugTracer,
                 tracing_until: datetime | None) -> None:
        self._who = who
        self._recorder = recorder
        self._tracer = tracer
        self._until = tracing_until
        self._started: dict[UUID, float] = {}

    async def on_chat_model_start(self, serialized: dict[str, Any], messages: list[list[BaseMessage]], *,
                                  run_id: UUID, **kwargs: Any) -> None:
        self._started[run_id] = time.monotonic()
        if self._tracer.active(self._until):
            await self._tracer.write(self._until, "prompt", {
                "run_id": str(run_id), "model": self._who.model,
                "messages": [[m.model_dump(exclude={"response_metadata"}) for m in batch] for batch in messages]})

    async def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        duration_ms = int((time.monotonic() - self._started.pop(run_id, time.monotonic())) * 1000)
        tokens_in = tokens_out = 0
        for generations in response.generations:
            for generation in generations:
                usage = getattr(getattr(generation, "message", None), "usage_metadata", None) or {}
                tokens_in += int(usage.get("input_tokens", 0))
                tokens_out += int(usage.get("output_tokens", 0))
        await self._recorder.record(self._who, tokens_in, tokens_out, duration_ms)
        if self._tracer.active(self._until):
            await self._tracer.write(self._until, "reply", {
                "run_id": str(run_id), "generations": [[g.message.model_dump(exclude={"response_metadata"})
                                                         if hasattr(g, "message") else g.text for g in batch]
                                                        for batch in response.generations]})

    async def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self._started.pop(run_id, None)

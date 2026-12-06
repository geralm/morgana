from __future__ import annotations

import time

from openai import AsyncOpenAI

from app.adapters.llm.langchain_agent_llm import ProviderFailure
from app.adapters.llm.provider_gate import ProviderGate
from app.adapters.llm.usage_recorder import ProviderIdentity, UsageRecorder
from app.ports.llm import Transcript
from app.shared.result import ErrorDetail, Result


class OpenAICompatibleTranscriber:
    """`ITranscriber` over `/v1/audio/transcriptions` (DL-97): OpenAI, or a local OpenAI-compatible server at the
    configured endpoint. One `usage` row per call with the tokens the provider reports (0 when none); no content
    is logged (AD-21); provider exceptions become a failed Result (rule 14)."""

    EXTENSIONS = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3",
                  "audio/wav": "wav"}

    def __init__(self, who: ProviderIdentity, key: str | None, endpoint: str | None, recorder: UsageRecorder,
                 gate: ProviderGate) -> None:
        self._who = who
        self._client = AsyncOpenAI(api_key=key or "not-needed", base_url=endpoint or None,
                                   timeout=ProviderGate.TIMEOUT_SECONDS, max_retries=ProviderGate.MAX_RETRIES)
        self._gate = gate
        self._recorder = recorder

    def available(self) -> bool:
        return True

    async def transcribe(self, audio: bytes, mime_type: str,
                         language_hint: str | None) -> Result[Transcript, ErrorDetail]:
        started = time.monotonic()
        name = f"voice.{self.EXTENSIONS.get(mime_type, 'webm')}"
        try:
            async with self._gate.slot():
                heard = await self._client.audio.transcriptions.create(
                    model=self._who.model, file=(name, audio, mime_type),
                    **({"language": language_hint} if language_hint else {}))
        except Exception as error:   # noqa: BLE001 — no SDK exception crosses the port (rule 14)
            return ProviderFailure.from_error(self._who, error)
        usage = getattr(heard, "usage", None)
        tokens_in = int(getattr(usage, "input_tokens", 0) or 0)
        tokens_out = int(getattr(usage, "output_tokens", 0) or 0)
        await self._recorder.record(self._who, tokens_in, tokens_out, int((time.monotonic() - started) * 1000))
        return Result.ok(Transcript((heard.text or "").strip()))

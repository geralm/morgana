from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from typing import Any

from app.application.ingestion.incoming_file import IncomingFile
from app.application.operations.commands.intake import (
    MarkUnprocessedRetriedCommand,
    RecordDocumentResultCommand,
    RecordFileCommand,
    RecordUnprocessedCommand,
)
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, DocumentKind, ProcessingStatus, TriggerType
from app.domain.models.events import DomainEvent, EventType
from app.domain.models.filter import Filter
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.retry_schedule import RetrySchedule
from app.ports.events import IEventBus
from app.ports.llm import ITranscriberResolver
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.storage import IStorageProvider
from app.shared.clock import Clock

_logger = logging.getLogger("app.voice")


@dataclass
class VoiceOutcome:
    """What happened to one voice note: its transcript (masked) or why it was not processed (FR-ERR-3)."""

    document_id: str
    filename: str
    status: str                                   # transcribed | failed
    transcript: str | None = None
    unprocessed: list[dict[str, Any]] = field(default_factory=list)


class VoiceIntake:
    """A voice note → its transcript (FR-CAP-2, agents.md §1). The audio is stored as received (encrypted, FR-CAP-3)
    and recorded as a `voice` document; the masked transcript is stored on it (INV-10) and then handled like a
    text message, with the voice note as evidence (`transcript`). If it cannot be transcribed, the note stays
    stored and becomes an unprocessed item with the reason (FR-ERR-2). Bookkeeping runs as the system."""

    EXTENSIONS = {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/mpeg": ".mp3",
                  "audio/wav": ".wav"}
    REASONS = {
        "capability_unavailable": "Voice notes need a transcription provider: add one in Settings → Providers.",
        "nothing_heard": "Nothing could be heard in this voice note.",
    }
    FAILED = "The voice note could not be transcribed. Try again later."

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService, storage: IStorageProvider,
                 transcriber: ITranscriberResolver, masker: CardNumberMasker, events: IEventBus, clock: Clock) -> None:
        self._units = units
        self._operations = operations
        self._storage = storage
        self._transcriber = transcriber
        self._masker = masker
        self._events = events
        self._clock = clock

    async def run(self, file: IncomingFile, message_id: str) -> VoiceOutcome:
        system = Context(Actor.SYSTEM, TriggerType.MESSAGE, message_id)
        outcome = VoiceOutcome(file.document_id, file.filename, "failed")
        await self._progress(file.document_id, "storing", None)
        now = self._clock.now()
        key = f"documents/{now:%Y}/{now:%m}/{file.document_id}{self.EXTENSIONS.get(file.mime_type, '.audio')}"
        stored = await self._storage.put(key, file.data, file.mime_type)
        recorded = await self._operations.execute(RecordFileCommand(
            document_id=file.document_id, kind=DocumentKind.VOICE, message_id=message_id, storage_key=key,
            mime_type=file.mime_type, size_bytes=len(file.data), filename=file.filename,
            sha256=hashlib.sha256(file.data).hexdigest()), system) if stored.is_success else stored
        if not recorded.is_success:
            outcome.unprocessed.append({"part": "whole", "reason_code": "storage_failed",
                                        "reason_text": "The voice note could not be stored."})
            return await self._done(outcome)
        await self._retried_earlier(file, system)
        return await self._done(await self.transcribe(file.document_id, file.data, file.mime_type, message_id, outcome))

    async def transcribe(self, document_id: str, audio: bytes, mime_type: str, message_id: str | None,
                         outcome: VoiceOutcome) -> VoiceOutcome:
        """Transcribes a stored voice note; also used to retry one from the unprocessed list (DL-93)."""
        system = Context(Actor.SYSTEM, TriggerType.MESSAGE, message_id or document_id)
        await self._progress(document_id, "transcribing", None)
        async with self._units.read() as uow:
            settings = (await uow.settings.get()).value
        resolved = await self._transcriber.resolve()
        heard = (await resolved.value.transcribe(audio, mime_type, settings.language if settings else None)
                 if resolved.is_success else resolved)
        if not heard.is_success:
            code = heard.error_details.code
            if RetrySchedule.retryable(heard.error_details):   # DL-139: retried automatically
                return await self._unprocessed(outcome, RetrySchedule.CODE, RetrySchedule.TEXT, system)
            return await self._unprocessed(outcome, code if code in self.REASONS else "transcription_failed",
                                           self.REASONS.get(code, self.FAILED), system)
        text = self._masker.mask(heard.value.text.strip())
        if not text:
            return await self._unprocessed(outcome, "nothing_heard", self.REASONS["nothing_heard"], system)
        await self._operations.execute(RecordDocumentResultCommand(
            document_id=document_id, processing_status=ProcessingStatus.PROCESSED, text=text), system)
        outcome.status, outcome.transcript = "transcribed", text
        return outcome

    async def _retried_earlier(self, file: IncomingFile, system: Context) -> None:
        """DL-93: the same voice note sent again (or retried) is being transcribed again here."""
        async with self._units.read() as uow:
            found = await uow.documents.find(Filter.where(sha256=hashlib.sha256(file.data).hexdigest()))
        for earlier in found.value if found.is_success else []:
            if (earlier.id != file.document_id and earlier.kind is DocumentKind.VOICE
                    and earlier.processing_status is ProcessingStatus.FAILED):
                await self._operations.execute(MarkUnprocessedRetriedCommand(document_id=earlier.id), system)

    async def _unprocessed(self, outcome: VoiceOutcome, code: str, text: str, system: Context) -> VoiceOutcome:
        outcome.unprocessed.append({"part": "whole", "reason_code": code, "reason_text": text})
        await self._operations.execute(RecordUnprocessedCommand(
            document_id=outcome.document_id, part="whole", reason_code=code, reason_text=text), system)
        await self._operations.execute(RecordDocumentResultCommand(
            document_id=outcome.document_id, processing_status=ProcessingStatus.FAILED), system)
        return outcome

    async def _done(self, outcome: VoiceOutcome) -> VoiceOutcome:
        await self._progress(outcome.document_id, "done", outcome.status)
        _logger.info("voice_done", extra={"fields": {"status": outcome.status,
                                                     "unprocessed": len(outcome.unprocessed)}})
        return outcome

    async def _progress(self, document_id: str, stage: str, detail: str | None) -> None:
        await self._events.publish(DomainEvent(EventType.PROGRESS,
                                               {"document_id": document_id, "stage": stage, "detail": detail}))

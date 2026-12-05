from __future__ import annotations

import hashlib

import dataclasses

from app.application.operations.commands.intake import (
    RecordDocumentCommand,
    RecordDocumentResultCommand,
    RecordFileCommand,
    DiscardDocumentFileCommand,
    DismissUnprocessedCommand,
    MarkUnprocessedRetriedCommand,
    RecordUnprocessedCommand,
    ResolveUnprocessedCommand,
    SubmitPlanCommand,
)
from app.application.operations.handler_context import HandlerContext
from app.domain.models.document import Document, UnprocessedItem
from app.domain.models.enums import ProcessingStatus, UnprocessedStatus
from app.domain.models.filter import Filter
from app.domain.models.plan import Plan
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer


class RecordDocumentHandler:
    """A text message becomes a document (kind `text`), masked (INV-10); `sha256` is of the
    normalized text, used later for resend detection (data-schema.md, operations.md §4)."""

    def __init__(self, normalizer: TextNormalizer) -> None:
        self._normalizer = normalizer

    async def handle(self, command: RecordDocumentCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        text = hc.mask(command.text) or ""
        digest = hashlib.sha256(self._normalizer.normalize(text).encode()).hexdigest()
        document = Document(id=hc.ids.new_id(), kind=command.kind, message_id=command.message_id, sha256=digest,
                            text=text, size_bytes=len(text.encode()), processing_status=ProcessingStatus.PROCESSED,
                            received_at=hc.clock.now())
        added = await hc.writer.add("documents", document)
        return added if not added.is_success else Result.ok(None)


class RecordFileHandler:
    """FR-CAP-3: the file's document row. The bytes are already in storage, unchanged and encrypted."""

    async def handle(self, command: RecordFileCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        document = Document(id=command.document_id, kind=command.kind, message_id=command.message_id,
                            storage_key=command.storage_key, mime_type=command.mime_type,
                            size_bytes=command.size_bytes, filename=hc.mask(command.filename),
                            sha256=command.sha256, processing_status=ProcessingStatus.PROCESSING,
                            received_at=hc.clock.now())
        added = await hc.writer.add("documents", document)
        return added if not added.is_success else Result.ok(None)


class RecordDocumentResultHandler:
    async def handle(self, command: RecordDocumentResultCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        found = await hc.require("documents", command.document_id)
        if not found.is_success:
            return found
        after = dataclasses.replace(found.value, processing_status=command.processing_status,
                                    document_type=command.document_type or found.value.document_type,
                                    report_json=command.report if command.report is not None else found.value.report_json,
                                    text=hc.mask(command.text) if command.text is not None else found.value.text)
        updated = await hc.writer.update("documents", found.value, after)
        return updated if not updated.is_success else Result.ok(None)


class RecordUnprocessedHandler:
    async def handle(self, command: RecordUnprocessedCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        found = await hc.require("documents", command.document_id)
        if not found.is_success:
            return found
        now = hc.clock.now()
        item = UnprocessedItem(id=hc.ids.new_id(), document_id=command.document_id, part=command.part,
                               reason_code=command.reason_code, reason_text=command.reason_text,
                               created_at=now, updated_at=now)
        added = await hc.writer.add("unprocessed", item)
        return added if not added.is_success else Result.ok(None)


class CloseUnprocessedHandler:
    """Dismiss or resolve one open unprocessed item (FR-ERR-2). Audited, so it can be undone (FR-EDT-3)."""

    def __init__(self, status: UnprocessedStatus) -> None:
        self._status = status

    async def handle(self, command: DismissUnprocessedCommand | ResolveUnprocessedCommand,
                     hc: HandlerContext) -> Result[None, ErrorDetail]:
        found = await hc.require("unprocessed", command.unprocessed_id)
        if not found.is_success:
            return found
        if found.value.status is not UnprocessedStatus.OPEN:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "not_open", "This item was already retried, entered or dismissed.",
                {"id": command.unprocessed_id, "status": found.value.status.value}))
        updated = await hc.writer.update("unprocessed", found.value, dataclasses.replace(found.value, status=self._status))
        return updated if not updated.is_success else Result.ok(None)


class MarkUnprocessedRetriedHandler:
    async def handle(self, command: MarkUnprocessedRetriedCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        found = await hc.uow.unprocessed.find(Filter.where(document_id=command.document_id,
                                                          status=UnprocessedStatus.OPEN))
        if not found.is_success:
            return found
        for item in found.value:
            updated = await hc.writer.update("unprocessed", item, dataclasses.replace(item, status=UnprocessedStatus.RETRIED))
            if not updated.is_success:
                return updated
        return Result.ok(None)


class DiscardDocumentFileHandler:
    async def handle(self, command: DiscardDocumentFileCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        found = await hc.require("documents", command.document_id)
        if not found.is_success:
            return found
        updated = await hc.writer.update("documents", found.value, dataclasses.replace(found.value, storage_key=None))
        return updated if not updated.is_success else Result.ok(None)


class SubmitPlanHandler:
    """Stores a Planning Mode plan with the data version it was made against (FR-MOD-3)."""

    MAX_STEPS = 50

    async def handle(self, command: SubmitPlanCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        if not command.summary.strip() or not command.steps or len(command.steps) > self.MAX_STEPS:
            return Result.fail(ErrorType.VALIDATION_ERROR,
                               ErrorDetail("invalid_input", "A plan needs a summary and 1 to 50 steps."))
        meta = await hc.uow.meta.get()
        if not meta.is_success:
            return meta
        now = hc.clock.now()
        steps = [{"step_id": f"s{i}", "depends_on": [], **step} for i, step in enumerate(command.steps, start=1)]
        plan = Plan(id=hc.ids.new_id(), message_id=command.message_id, steps_json=steps,
                    summary=hc.mask(command.summary) or "", data_version=meta.value.data_version,
                    created_at=now, updated_at=now)
        added = await hc.writer.add("plans", plan)
        return added if not added.is_success else Result.ok(None)

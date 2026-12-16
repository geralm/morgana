from __future__ import annotations

import dataclasses
import hashlib
from typing import Any

from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.intake import (
    DiscardDocumentFileCommand,
    DismissUnprocessedCommand,
    EndUnprocessedRetriesCommand,
    MarkUnprocessedRetriedCommand,
    RecordDocumentCommand,
    RecordDocumentResultCommand,
    RecordFileCommand,
    RecordUnprocessedCommand,
    ResolveUnprocessedCommand,
    SubmitPlanCommand,
)
from app.application.operations.handler_context import HandlerContext
from app.application.operations.stored_command_masker import StoredCommandMasker
from app.application.plans.plan_targets import PlanTargets
from app.domain.models.document import Document, UnprocessedItem
from app.domain.models.enums import PlanStatus, ProcessingStatus, UnprocessedStatus
from app.domain.models.filter import Filter
from app.domain.models.plan import Plan
from app.domain.rules.retry_schedule import RetrySchedule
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
            return found.propagate()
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
            return found.propagate()
        now = hc.clock.now()
        item = UnprocessedItem(id=hc.ids.new_id(), document_id=command.document_id, part=command.part,
                               reason_code=command.reason_code, reason_text=command.reason_text,
                               created_at=now, updated_at=now)
        if command.reason_code == RetrySchedule.CODE:   # DL-139: count the failures of this input and schedule
            # the same input sent again or retried is a new document with the same content (DL-93)
            same = {command.document_id}
            if found.value.sha256:
                copies = await hc.uow.documents.find(Filter.where(sha256=found.value.sha256))
                same |= {d.id for d in (copies.value if copies.is_success else [])}
            earlier = await hc.uow.unprocessed.find(Filter.where(reason_code=RetrySchedule.CODE))
            before = [e for e in (earlier.value if earlier.is_success else []) if e.document_id in same]
            attempts = 1 + max((e.attempts for e in before), default=0)
            first = min((e.first_failed_at or e.created_at for e in before), default=now)
            item = dataclasses.replace(item, attempts=attempts, first_failed_at=first,
                                       next_retry_at=RetrySchedule().next_try(attempts, now))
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
            return found.propagate()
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
            return found.propagate()
        for item in found.value:
            updated = await hc.writer.update("unprocessed", item, dataclasses.replace(item, status=UnprocessedStatus.RETRIED))
            if not updated.is_success:
                return updated.propagate()
        return Result.ok(None)


class EndUnprocessedRetriesHandler:
    async def handle(self, command: EndUnprocessedRetriesCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        found = await hc.require("unprocessed", command.unprocessed_id)
        if not found.is_success:
            return found.propagate()
        updated = await hc.writer.update("unprocessed", found.value, dataclasses.replace(found.value, next_retry_at=None))
        return updated if not updated.is_success else Result.ok(None)


class DiscardDocumentFileHandler:
    async def handle(self, command: DiscardDocumentFileCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        found = await hc.require("documents", command.document_id)
        if not found.is_success:
            return found.propagate()
        updated = await hc.writer.update("documents", found.value, dataclasses.replace(found.value, storage_key=None))
        return updated if not updated.is_success else Result.ok(None)


class SubmitPlanHandler:
    """Stores a Planning Mode plan, or revises a draft one (DL-113), with the data version it was made against and,
    per step, the versions of the records it would change, so the plan can be re-checked before it runs (FR-MOD-3).
    Steps are exact operation commands; their free text is masked (INV-10)."""

    MAX_STEPS = 50

    def __init__(self, serializer: CommandSerializer, masker: StoredCommandMasker, targets: PlanTargets) -> None:
        self._serializer = serializer
        self._masker = masker
        self._targets = targets

    async def handle(self, command: SubmitPlanCommand, hc: HandlerContext) -> Result[None, ErrorDetail]:
        if not command.summary.strip() or not command.steps or len(command.steps) > self.MAX_STEPS:
            return self._invalid("A plan needs a summary and 1 to 50 steps.")
        found = await hc.require("plans", command.plan_id) if command.plan_id else None
        if found is not None and not found.is_success:
            return found
        if found is not None and found.value.status is not PlanStatus.DRAFT:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("plan_closed", "That plan already ran."))
        # A file's registration steps (`f1`, `f2`…, DL-115) come first; the assistant's own steps are `s1`, `s2`…
        # A revision keeps the earlier files' steps: the assistant cannot restate them (DL-113).
        kept = [s for s in found.value.steps_json if s.get("from_file")] if found is not None else []
        steps: list[dict[str, Any]] = list(kept)
        counts = {"f": len(kept), "s": 0}
        for n, step in enumerate(command.steps, start=1):
            parsed = self._serializer.from_json(step.get("command") or {})
            if not parsed.is_success:
                return self._invalid(f"Step {n} is not an operation the app knows.")
            depends = [str(d) for d in step.get("depends_on") or []]
            earlier = {s["step_id"] for s in steps}
            if any(d not in earlier for d in depends):
                return self._invalid(f"Step {n} can only depend on earlier steps.")
            stored = self._masker.mask(self._serializer.to_json(parsed.value))
            targets = await self._targets.versions(hc.uow, stored)
            if not targets.is_success:
                return targets.propagate()
            prefix = "f" if step.get("from_file") else "s"
            counts[prefix] += 1
            steps.append({"step_id": f"{prefix}{counts[prefix]}", "depends_on": depends,
                          "description": hc.mask(str(step.get("description") or stored["command"])),
                          "command": stored, "targets": targets.value,
                          **({"from_file": True} if prefix == "f" else {})})
        if len(steps) > self.MAX_STEPS:
            return self._invalid("A plan needs a summary and 1 to 50 steps.")
        meta = await hc.uow.meta.get()
        if not meta.is_success:
            return meta.propagate()
        hc.report.update(steps=len(steps), file_steps=sum(1 for s in steps if s.get("from_file")))
        summary = hc.mask(command.summary) or ""
        if found is not None:
            revised = dataclasses.replace(found.value, steps_json=steps, summary=summary,
                                          data_version=meta.value.data_version)
            updated = await hc.writer.update("plans", found.value, revised)
            hc.report["plan_id"] = found.value.id
            return updated if not updated.is_success else Result.ok(None)
        now = hc.clock.now()
        plan = Plan(id=hc.ids.new_id(), message_id=command.message_id, steps_json=steps, summary=summary,
                    data_version=meta.value.data_version, created_at=now, updated_at=now)
        added = await hc.writer.add("plans", plan)
        hc.report["plan_id"] = plan.id
        return added if not added.is_success else Result.ok(None)

    @staticmethod
    def _invalid(message: str) -> Result[None, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_input", message))
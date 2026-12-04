from __future__ import annotations

import hashlib

from app.application.operations.commands.intake import RecordDocumentCommand, SubmitPlanCommand
from app.application.operations.handler_context import HandlerContext
from app.domain.models.document import Document
from app.domain.models.enums import ProcessingStatus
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

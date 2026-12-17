from __future__ import annotations

from typing import Callable

from app.application.conversation.message_service import AcceptedMessage, MessageService
from app.application.ingestion.document_files import DocumentFiles
from app.domain.models.enums import UnprocessedStatus
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result


class UnprocessedRetry:
    """Retry from the unprocessed list (FR-ERR-2, DL-93): the stored original is sent again in the chat, as if the
    owner had resent it. Ingestion then reads only what is still missing (FR-DUP-5), marks the earlier items
    `retried`, and the assistant's reply says what was and was not processed (FR-ERR-3)."""

    def __init__(self, units: IUnitOfWorkFactory, files: DocumentFiles, messages: MessageService,
                 start_turn: Callable[[AcceptedMessage], None]) -> None:
        self._units = units
        self._files = files
        self._messages = messages
        self._start_turn = start_turn

    async def retry(self, unprocessed_id: str) -> Result[AcceptedMessage, ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.unprocessed.get(unprocessed_id)
        if not found.is_success:
            return found.propagate()
        item = found.value
        if item is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Unprocessed item not found.",
                                                                {"id": unprocessed_id}))
        if item.status is not UnprocessedStatus.OPEN:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "not_open", "This item was already retried, entered or dismissed.",
                {"id": unprocessed_id, "status": item.status.value}))
        original = await self._files.original(item.document_id)
        if not original.is_success:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "no_original", "The original of this item is not stored, so it cannot be retried.",
                {"id": unprocessed_id}))
        accepted = await self._messages.accept("", [(original.value.filename, original.value.data)])
        if accepted.is_success:
            self._start_turn(accepted.value)
        return accepted

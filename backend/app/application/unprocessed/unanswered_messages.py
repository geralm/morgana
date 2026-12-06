from __future__ import annotations

from app.application.operations.commands.intake import RecordUnprocessedCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import Actor, TriggerType
from app.domain.models.filter import Filter
from app.domain.rules.retry_schedule import RetrySchedule
from app.ports.persistence import IUnitOfWorkFactory


class UnansweredMessages:
    """DL-140: a message whose answer failed because the provider did not answer, and whose turn saved nothing, is
    kept as an unprocessed item of its text, so the retry worker answers it later. A turn that saved something is
    not kept: its data is stored, and running it again could register it twice."""

    REPLY = "The AI provider did not answer. Your message is kept and will be answered automatically."

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService) -> None:
        self._units = units
        self._operations = operations

    async def writes(self, message_id: str) -> int:
        """Audited changes triggered by this message so far."""
        async with self._units.read() as uow:
            found = await uow.audit.find(Filter.where(trigger_id=message_id))
        return len(found.value) if found.is_success else 0

    async def keep(self, document_id: str, message_id: str) -> bool:
        kept = await self._operations.execute(RecordUnprocessedCommand(
            document_id=document_id, part="whole", reason_code=RetrySchedule.CODE, reason_text=RetrySchedule.TEXT),
            Context(Actor.SYSTEM, TriggerType.MESSAGE, message_id))
        return kept.is_success

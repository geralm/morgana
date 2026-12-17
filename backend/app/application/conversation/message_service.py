from __future__ import annotations

import datetime as dt
import zoneinfo
from dataclasses import dataclass, field

from app.application.conversation.conversation_store import ConversationStore
from app.application.ingestion.incoming_file import IncomingFile, UploadPolicy
from app.application.operations.commands.intake import RecordDocumentCommand
from app.application.operations.context import Context
from app.application.operations.operations_service import OperationsService
from app.domain.models.conversation import ConversationMessage
from app.domain.models.enums import Actor, Lifecycle, MessageRole, Mode, PlanStatus, ReviewStatus, TriggerType
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class AcceptedMessage:
    """`POST /messages` → 202: the reply streams over SSE under `reply_id` (api.md §3)."""

    message_id: str
    reply_id: str
    document_id: str | None  # the text's document; None for a message with files only
    text: str             # masked, as stored
    review_item_id: str | None = None   # the open card this message answers in words (FR-REV-4)
    files: tuple[IncomingFile, ...] = ()   # read by ingestion before the assistant answers (agents.md §1)
    answers_plan: bool = False   # the card answered is a draft plan (DL-110)


@dataclass(frozen=True)
class TurnFacts:
    """What the assistant needs to know for one turn, read when the turn starts (agents.md §3)."""

    mode: Mode
    home_currency: str
    today: dt.date                     # the owner's business date (DL-26, DL-46)
    default_account_id: str | None
    accounts: dict[str, str] = field(default_factory=dict)   # name → id, active accounts


class MessageService:
    """Receives a text message (FR-CAP-1): stores it masked (INV-10), records it as a document so it
    can be evidence (DL-23, NFR-12), and gives the assistant its turn facts."""

    MAX_LENGTH = 4000

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService, store: ConversationStore,
                 clock: Clock, ids: IdGenerator, uploads: UploadPolicy | None = None) -> None:
        self._uploads = uploads or UploadPolicy()
        self._units = units
        self._operations = operations
        self._store = store
        self._clock = clock
        self._ids = ids

    async def accept_text(self, text: str, review_item_id: str | None = None) -> Result[AcceptedMessage, ErrorDetail]:
        return await self.accept(text, [], review_item_id)

    async def accept(self, text: str, files: list[tuple[str, bytes]],
                     review_item_id: str | None = None) -> Result[AcceptedMessage, ErrorDetail]:
        """Text and/or files (FR-CAP-1, DL-57). Files are checked here and stored by ingestion."""
        if (not text.strip() and not files) or len(text) > self.MAX_LENGTH:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", f"Write a message (up to {self.MAX_LENGTH} characters) or attach a file.",
                {"fields": ["text"]}))
        counted = self._uploads.check_count(len(files))
        if not counted.is_success:
            return counted.propagate()
        incoming: list[IncomingFile] = []
        for filename, data in files:
            mime = self._uploads.check_file(filename, data)
            if not mime.is_success:
                return mime.propagate()
            name = (filename or "file").rsplit("/", 1)[-1][:UploadPolicy.MAX_NAME]
            incoming.append(IncomingFile(self._ids.new_id(), name, mime.value, data))
        answers_plan = False
        if review_item_id is not None:
            answerable = await self._open_card(review_item_id)
            if not answerable.is_success:
                return answerable.propagate()
            answers_plan = answerable.value
        message_id, reply_id = self._ids.new_id(), self._ids.new_id()
        document_id: str | None = None
        if text.strip():
            recorded = await self._operations.execute(RecordDocumentCommand(message_id=message_id, text=text),
                                                      Context(Actor.SYSTEM, TriggerType.MESSAGE, message_id))
            if not recorded.is_success:
                return recorded.propagate()
            document_id = recorded.value.created_ids[0]
        ids = ([document_id] if document_id else []) + [f.document_id for f in incoming]
        stored = await self._store.add(message_id, MessageRole.USER, text, document_ids=ids)
        if not stored.is_success:
            return stored.propagate()
        return Result.ok(AcceptedMessage(message_id, reply_id, document_id, stored.value.content, review_item_id,
                                         tuple(incoming), answers_plan))

    async def _open_card(self, review_item_id: str) -> Result[bool, ErrorDetail]:
        """Only an open card can be answered in words; a plan card while it is a draft (DL-110). True for a plan."""
        async with self._units.read() as uow:
            found = await uow.review_items.get(review_item_id)
            plan = await uow.plans.get(review_item_id) if found.is_success and found.value is None else None
        if not found.is_success:
            return found.propagate()
        if plan is not None and plan.is_success and plan.value is not None:
            if plan.value.status is not PlanStatus.DRAFT:
                return Result.fail(ErrorType.CONFLICT, ErrorDetail("not_open", "This plan already ran.",
                                                                   {"id": review_item_id}))
            return Result.ok(True)
        if found.value is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Review item not found.",
                                                                {"id": review_item_id}))
        if found.value.status is not ReviewStatus.OPEN:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("not_open", "This card was already decided.",
                                                               {"id": review_item_id}))
        return Result.ok(False)

    async def history(self, before: dt.datetime | None, limit: int) -> Result[list[ConversationMessage], ErrorDetail]:
        return await self._store.page(before, limit)

    async def turn_facts(self) -> Result[TurnFacts, ErrorDetail]:
        async with self._units.read() as uow:
            settings = await uow.settings.get()
            accounts = await uow.accounts.find(Filter.where(lifecycle=Lifecycle.ACTIVE), order_by=["name"])
        if not settings.is_success:
            return settings.propagate()
        if not accounts.is_success:
            return accounts.propagate()
        s = settings.value
        if s is None or not s.home_currency:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("setup_required", "Finish setting up the app first."))
        zone = zoneinfo.ZoneInfo(s.timezone) if s.timezone else dt.timezone.utc
        return Result.ok(TurnFacts(mode=s.mode, home_currency=s.home_currency,
                                   today=self._clock.now().astimezone(zone).date(),
                                   default_account_id=s.default_account_id,
                                   accounts={a.name: a.id for a in accounts.value}))

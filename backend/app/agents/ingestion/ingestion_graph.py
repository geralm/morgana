from __future__ import annotations

import dataclasses
import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.application.classification.category_suggester import CategorySuggester
from app.application.ingestion.extraction_checker import (
    CheckContext,
    CheckedExtraction,
    ExtractionChecker,
    PendingValue,
)
from app.application.ingestion.extraction_result import ExtractionBatch
from app.application.ingestion.incoming_file import IncomingFile
from app.application.operations.commands.intake import (
    DiscardDocumentFileCommand,
    MarkUnprocessedRetriedCommand,
    RecordDocumentResultCommand,
    RecordFileCommand,
    RecordUnprocessedCommand,
)
from app.application.operations.commands.movements import NewMovement, RegisterMovementsCommand
from app.application.operations.context import Context, OperationStatus
from app.application.operations.operations_service import OperationsService
from app.domain.models.enums import (
    Actor,
    DocumentKind,
    DocumentType,
    EvidenceKind,
    Mode,
    ProcessingStatus,
    TriggerType,
    UnprocessedStatus,
)
from app.domain.models.events import DomainEvent, EventType
from app.domain.models.filter import Filter
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.retry_schedule import RetrySchedule
from app.ports.document_parser import IDocumentParser, ParsedDocument
from app.ports.events import IEventBus
from app.ports.llm import ContentPart, IAgentLLMResolver, IVisionLLMResolver
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.photo_metadata import IPhotoCaptureDate
from app.ports.storage import IStorageProvider
from app.shared.clock import Clock
from app.shared.currency_catalog import CurrencyCatalog

_logger = logging.getLogger("app.ingestion")


@dataclass
class IngestionOutcome:
    """Facts for the assistant's summary (DL-59): counts and states, never computed figures."""

    document_id: str
    filename: str
    kind: str                                   # photo | pdf
    status: str                                 # registered | proposed | planned | not_registered | failed | duplicate
    document_type: str | None = None
    movements: int = 0
    items: int = 0
    pending: list[dict[str, Any]] = field(default_factory=list)
    account_from_card: bool = False
    foreign_currency: str | None = None
    unprocessed: list[dict[str, str]] = field(default_factory=list)
    review_item_ids: list[str] = field(default_factory=list)
    planned_commands: list[Any] = field(default_factory=list)
    duplicate_of: str | None = None             # FR-DUP-2: the file was already processed (its filename)
    retried_pages: list[int] = field(default_factory=list)   # FR-DUP-5: only these pages were read again
    matching: dict[str, int] = field(default_factory=dict)   # FR-DUP-2–4: duplicates, attached, uncertain


class EvidencePages:
    """The page of each evidence line of a PDF (NFR-12, DL-60): where its printed text appears in the parsed
    document. The model gives one page per receipt; an invoice whose lines run over several pages needs the
    page of each line, so evidence opens the original at the right page. Not found → the receipt's page."""

    def locate(self, checked: CheckedExtraction, parsed: ParsedDocument) -> CheckedExtraction:
        if checked.movement is None:
            return checked
        pages = [(a.page, self._norm(a.text)) for a in parsed.artifacts if a.page is not None]
        evidence = []
        for row in checked.movement.evidence:
            wanted = self._norm(row.source_text or "")
            page = next((number for number, text in pages if wanted and wanted in text), row.page)
            evidence.append(dataclasses.replace(row, page=page))
        return dataclasses.replace(checked, movement=dataclasses.replace(checked.movement, evidence=evidence))

    @staticmethod
    def _norm(text: str) -> str:
        return " ".join(text.replace("|", " ").split()).casefold()


class _State(TypedDict, total=False):
    file: IncomingFile
    message_id: str
    mode: Mode
    home_currency: str
    document_id: str
    kind: DocumentKind
    parsed: ParsedDocument | None
    batch: ExtractionBatch | None
    checked: list[CheckedExtraction]
    movements: list[NewMovement]
    outcome: IngestionOutcome
    stop: bool
    only_pages: set[int] | None                 # FR-DUP-5: a resend of a partly processed PDF


class IngestionGraph:
    """Photo or PDF → movements, through the operations layer (agents.md §2, AD-19, AD-20).

    `store → route → read → mask → extract → check → split_failed → match → classify → handoff`.
    The LLM is used only in `extract`; it copies values as printed and `check` reads them (DL-62).
    `classify` adds the agent's category suggestions (DL-75); `decide` arrives in Epic 9. Bookkeeping runs as
    the system; the movements go through `register_movements` as the agent, so Pilot proposes them and
    Planning only returns the would-be command (operations.md §2). A `progress` event marks each stage
    (NFR-10). Logs carry stages and counts only (AD-21).
    """

    PHOTO_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    PDF_TYPES = {"application/pdf": ".pdf"}
    PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "extraction.md"

    def __init__(self, units: IUnitOfWorkFactory, operations: OperationsService, storage: IStorageProvider,
                 parser: IDocumentParser, agent_llm: IAgentLLMResolver, vision_llm: IVisionLLMResolver,
                 checker: ExtractionChecker, masker: CardNumberMasker, currencies: CurrencyCatalog,
                 events: IEventBus, clock: Clock, suggester: CategorySuggester,
                 capture_dates: IPhotoCaptureDate) -> None:
        self._units = units
        self._capture_dates = capture_dates
        self._operations = operations
        self._storage = storage
        self._parser = parser
        self._agent_llm = agent_llm
        self._vision_llm = vision_llm
        self._checker = checker
        self._masker = masker
        self._currencies = currencies
        self._events = events
        self._clock = clock
        self._suggester = suggester
        self._instructions = self.PROMPT.read_text(encoding="utf-8")
        self._pages = EvidencePages()
        self._graph = self._build()

    async def run(self, file: IncomingFile, message_id: str) -> IngestionOutcome:
        async with self._units.read() as uow:
            settings = (await uow.settings.get()).value
        mode = settings.mode if settings else Mode.PILOT
        home = (settings.home_currency if settings else None) or "EUR"
        state: _State = await self._graph.ainvoke({"file": file, "message_id": message_id, "mode": mode,
                                                   "home_currency": home})
        outcome = state["outcome"]
        await self._progress(outcome.document_id, "done", outcome.status)
        _logger.info("ingestion_done", extra={"fields": {
            "kind": outcome.kind, "status": outcome.status, "movements": outcome.movements, "items": outcome.items,
            "pending": len(outcome.pending), "unprocessed": len(outcome.unprocessed)}})
        return outcome

    # ---- graph -----------------------------------------------------------------------------------

    def _build(self) -> Any:
        builder = StateGraph(_State)
        nodes = [("store", self._store), ("read", self._read), ("mask", self._mask), ("extract", self._extract),
                 ("check", self._check), ("split_failed", self._split_failed), ("match", self._match),
                 ("classify", self._classify), ("handoff", self._handoff)]
        for name, node in nodes:
            builder.add_node(name, node)
        builder.add_edge(START, "store")
        for (name, _), (following, _) in zip(nodes, nodes[1:]):
            builder.add_conditional_edges(name, self._next(following), [following, END])
        builder.add_edge("handoff", END)
        return builder.compile()

    @staticmethod
    def _next(following: str) -> Any:
        return lambda state: END if state.get("stop") else following

    # ---- nodes -----------------------------------------------------------------------------------

    async def _store(self, state: _State) -> dict[str, Any]:
        """FR-CAP-3: the file is stored as received (encrypted at rest), then its document row. `route` is here:
        the kind follows the MIME type (agents.md §2)."""
        file = state["file"]
        document_id = file.document_id   # chosen when the message was accepted, so the message lists it
        kind = DocumentKind.PHOTO if file.mime_type in self.PHOTO_TYPES else DocumentKind.PDF
        extension = self.PHOTO_TYPES.get(file.mime_type) or self.PDF_TYPES[file.mime_type]
        outcome = IngestionOutcome(document_id, file.filename, kind.value, "failed")
        await self._progress(document_id, "storing", None)
        digest = hashlib.sha256(file.data).hexdigest()
        earlier = await self._earlier(digest)
        if earlier is not None and earlier.storage_key:
            key = earlier.storage_key        # DL-66: the same bytes are stored once
        else:
            now = self._clock.now()
            key = f"documents/{now:%Y}/{now:%m}/{document_id}{extension}"
            stored = await self._storage.put(key, file.data, file.mime_type)
            if not stored.is_success:
                outcome.unprocessed.append({"part": "whole", "reason_code": "storage_failed"})
                return {"outcome": outcome, "stop": True}
        recorded = await self._operations.execute(RecordFileCommand(
            document_id=document_id, kind=kind, message_id=state["message_id"], storage_key=key,
            mime_type=file.mime_type, size_bytes=len(file.data), filename=file.filename, sha256=digest),
            self._system(state))
        if not recorded.is_success:
            outcome.unprocessed.append({"part": "whole", "reason_code": "storage_failed"})
            return {"outcome": outcome, "stop": True}
        found = {"document_id": document_id, "kind": kind, "outcome": outcome}
        failed_pages: set[int] = set()
        if earlier is not None and earlier.processing_status in (ProcessingStatus.FAILED, ProcessingStatus.PARTIAL):
            failed_pages = await self._failed_pages(earlier.id)   # read before they are marked retried
            # DL-93: sent again, so the earlier copy's open items are now being retried here.
            await self._operations.execute(MarkUnprocessedRetriedCommand(document_id=earlier.id), self._system(state))
        if earlier is None or earlier.processing_status is ProcessingStatus.FAILED:
            return found                     # never read, or failed whole: read it again
        if failed_pages:                     # FR-DUP-5, rule 6: only the pages that failed before
            outcome.retried_pages = sorted(failed_pages)
            return {**found, "only_pages": failed_pages}
        # FR-DUP-2, rule 1: already processed → nothing is registered again, and the owner is told.
        outcome.status, outcome.duplicate_of = "duplicate", earlier.filename or earlier.id
        await self._operations.execute(RecordDocumentResultCommand(
            document_id=document_id, processing_status=ProcessingStatus.PROCESSED,
            document_type=earlier.document_type, report={"duplicate_of": earlier.id}), self._system(state))
        return {**found, "stop": True}

    async def _discard(self, state: _State) -> None:
        """FR-CAP-4, DL-96: a non-financial file is not kept. The document stays, without its file; the bytes are
        deleted unless another document holds the same ones (DL-66)."""
        async with self._units.read() as uow:
            document = (await uow.documents.get(state["document_id"])).value
            key = document.storage_key if document else None
            sharing = (await uow.documents.find(Filter.where(storage_key=key))).value if key else []
        discarded = await self._operations.execute(DiscardDocumentFileCommand(document_id=state["document_id"]),
                                                   self._system(state))
        if key and discarded.is_success and not [d for d in sharing or [] if d.id != state["document_id"]]:
            deleted = await self._storage.delete(key)
            if not deleted.is_success:
                _logger.warning("file_not_deleted", extra={"fields": {"code": deleted.error_details.code}})

    async def _earlier(self, digest: str) -> Any:
        """The latest earlier file with the same bytes, if any (photos and PDFs; text has its own rule)."""
        async with self._units.read() as uow:
            found = await uow.documents.find(Filter.where(sha256=digest))
        files = [d for d in (found.value if found.is_success else [])
                 if d.kind in (DocumentKind.PHOTO, DocumentKind.PDF)]
        return max(files, key=lambda d: d.received_at, default=None)

    async def _failed_pages(self, document_id: str) -> set[int]:
        async with self._units.read() as uow:
            found = await uow.unprocessed.find(Filter.where(document_id=document_id))
        pages: set[int] = set()
        for item in (found.value if found.is_success else []):
            if item.status is UnprocessedStatus.OPEN and item.part.startswith("page "):
                pages.add(int(item.part.removeprefix("page ")))
        return pages

    async def _read(self, state: _State) -> dict[str, Any]:
        """PDF → docingest (AD-7). Photo → no reading step (AD-20); without a vision provider it stops here."""
        if state["kind"] is DocumentKind.PHOTO:
            vision = await self._vision_llm.resolve()
            if vision.is_success and not vision.value.available():
                return await self._unprocessed(state, "whole", "vision_unavailable",
                                               "Photo reading needs a vision provider", ProcessingStatus.FAILED)
            return {}
        await self._progress(state["document_id"], "reading", None)
        parsed = await self._parser.parse(state["file"].data, state["file"].filename)
        if not parsed.is_success:
            return await self._unprocessed(state, "whole", parsed.error_details.code,
                                           "The document reader is not available.", ProcessingStatus.FAILED)
        document = parsed.value
        report = {"status": document.status, "pages": [
            {"page": p.page, "status": p.status, "tool": p.tool, "warnings": p.warnings} for p in document.pages]}
        await self._operations.execute(RecordDocumentResultCommand(
            document_id=state["document_id"], processing_status=ProcessingStatus.PROCESSING, report=report),
            self._system(state))
        if document.status == "failed":
            encrypted = any("password" in w.lower() or "encrypt" in w.lower() for w in document.warnings)
            code, text = (("password_protected", "Remove the password and send the PDF again.") if encrypted
                          else ("unreadable", "The document could not be read."))
            return await self._unprocessed(state, "whole", code, text, ProcessingStatus.FAILED)
        return {"parsed": document}

    async def _mask(self, state: _State) -> dict[str, Any]:
        """INV-10: card and account numbers are reduced to their last 4 in all text before it goes anywhere."""
        parsed = state.get("parsed")
        if parsed is None:
            return {}
        masked = [type(a)(a.kind, a.page, self._masker.mask(a.text), a.heading_level,
                          [[self._masker.mask(c) for c in row] for row in a.rows]) for a in parsed.artifacts]
        return {"parsed": ParsedDocument(masked, parsed.status, parsed.page_count, parsed.pages, parsed.sha256,
                                         parsed.warnings)}

    async def _extract(self, state: _State) -> dict[str, Any]:
        await self._progress(state["document_id"], "extracting", None)
        if state["kind"] is DocumentKind.PHOTO:
            vision = await self._vision_llm.resolve()
            result = await vision.value.extract(state["file"].data, state["file"].mime_type, ExtractionBatch,
                                                self._instructions) if vision.is_success else vision
        else:
            agent = await self._agent_llm.resolve()
            parsed = state.get("parsed")
            only = state.get("only_pages")
            if parsed is not None and only:   # FR-DUP-5: the pages already registered are not read again
                parsed = ParsedDocument([a for a in parsed.artifacts if a.page in only], parsed.status,
                                        parsed.page_count, [p for p in parsed.pages if p.page in only],
                                        parsed.sha256, parsed.warnings)
            text = parsed.markdown() if parsed else ""
            result = await agent.value.structured(self._instructions, [ContentPart(text=text)], ExtractionBatch) \
                if agent.is_success else agent
        if not result.is_success:
            code = result.error_details.code
            text = ("Reading documents needs an AI provider." if code == "capability_unavailable"
                    else "The AI provider did not answer. Try again later.")
            if RetrySchedule.retryable(result.error_details):   # DL-139: retried automatically
                code, text = RetrySchedule.CODE, RetrySchedule.TEXT
            return await self._unprocessed(state, "whole", code, text, ProcessingStatus.FAILED)
        return {"batch": result.value}

    async def _check(self, state: _State) -> dict[str, Any]:
        async with self._units.read() as uow:
            accounts = (await uow.accounts.find(Filter.all())).value or []
        exponent = self._currencies.exponent(state["home_currency"])
        evidence_kind = EvidenceKind.PHOTO if state["kind"] is DocumentKind.PHOTO else EvidenceKind.DOCUMENT_TEXT
        taken = self._capture_dates.read(state["file"].data) if state["kind"] is DocumentKind.PHOTO else None
        ctx = CheckContext(state["document_id"], evidence_kind, state["home_currency"],
                           exponent.value if exponent.is_success else 2, accounts,
                           taken.value if taken is not None and taken.is_success else None)
        batch: ExtractionBatch = state["batch"]
        results = batch.results
        if state["kind"] is DocumentKind.PHOTO:      # a photo has no pages, whatever the model said
            results = [r.model_copy(update={"page": None}) for r in results]
        checked = [self._checker.check(result, ctx) for result in results]
        parsed = state.get("parsed")
        if parsed is not None:
            checked = [self._pages.locate(c, parsed) for c in checked]
        return {"checked": checked}

    async def _split_failed(self, state: _State) -> dict[str, Any]:
        """Failed pages → unprocessed (FR-ERR-1). Statements and non-financial documents register nothing (DL-58)."""
        outcome, checked = state["outcome"], state["checked"]
        parsed = state.get("parsed")
        only = state.get("only_pages")
        for page in (parsed.pages if parsed else []):
            if page.status == "failed" and (not only or page.page in only):
                await self._record_unprocessed(state, f"page {page.page}", "page_unreadable",
                                               "This page could not be read.")
        movements = [c.movement for c in checked if c.movement is not None]
        types = [c.document_type for c in checked]
        document_type = (DocumentType.INVOICE if DocumentType.INVOICE in types else DocumentType.RECEIPT if movements
                         else types[0] if types else DocumentType.UNKNOWN)
        outcome.document_type = document_type.value
        if not movements:
            if document_type is DocumentType.STATEMENT:
                return await self._unprocessed(state, "whole", "statement_not_supported",
                                               "Statements are not supported yet.", ProcessingStatus.UNSUPPORTED,
                                               document_type, outcome_status="not_registered")
            reason = "non_financial" if document_type is DocumentType.NON_FINANCIAL else "nothing_found"
            await self._operations.execute(RecordDocumentResultCommand(
                document_id=state["document_id"], processing_status=ProcessingStatus.PROCESSED,
                document_type=document_type), self._system(state))
            if document_type is DocumentType.NON_FINANCIAL:
                await self._discard(state)
            outcome.status = "not_registered"
            outcome.unprocessed.append({"part": "whole", "reason_code": reason})
            return {"outcome": outcome, "stop": True}
        outcome.movements = len(movements)
        outcome.items = sum(len(m.items) for m in movements)
        outcome.pending = [self._pending(p) for c in checked for p in c.pending]
        outcome.account_from_card = any(c.account_matched for c in checked)
        foreign = next((c.currency for c in checked if c.currency and c.currency.foreign), None)
        outcome.foreign_currency = (foreign.code or foreign.printed) if foreign else None
        return {"movements": movements, "outcome": outcome}

    async def _match(self, state: _State) -> dict[str, Any]:
        await self._progress(state["document_id"], "matching", None)   # matching rules arrive in Epic 5
        return {}

    async def _classify(self, state: _State) -> dict[str, Any]:
        """Suggestions for products without a hint (DL-75). Hints themselves are looked up when the movements
        are written, so a Pilot approval days later still uses the latest ones (operations.md §5)."""
        await self._progress(state["document_id"], "classifying", None)
        return {"movements": await self._suggester.suggest(state["movements"])}

    async def _handoff(self, state: _State) -> dict[str, Any]:
        """One `register_movements` as the agent: Automatic executes, Pilot proposes, Planning only returns it."""
        outcome = state["outcome"]
        command = RegisterMovementsCommand(movements=state["movements"])
        partial = bool(outcome.unprocessed)
        if state["mode"] is Mode.PLANNING:
            outcome.status = "planned"
            outcome.planned_commands = [command]
        else:
            result = await self._operations.execute(command, Context(Actor.AGENT, TriggerType.MESSAGE,
                                                                     state["message_id"]))
            if not result.is_success:
                _logger.warning("ingestion_handoff_failed", extra={"fields": {"code": result.error_details.code}})
                return await self._unprocessed(state, "whole", result.error_details.code,
                                               "The receipt could not be registered.", ProcessingStatus.FAILED)
            outcome.review_item_ids = list(result.value.review_item_ids)
            matching = result.value.details.get("matching", {})
            outcome.matching = {"duplicates": len(matching.get("duplicates", [])),
                                "attached": len(matching.get("attached_to", [])),
                                "uncertain": len(matching.get("uncertain", []))}
            if result.value.status is OperationStatus.PROPOSED:
                outcome.status = "proposed"
            elif result.value.status is OperationStatus.NO_CHANGE and outcome.matching["duplicates"]:
                outcome.status = "duplicate"     # FR-DUP-2: the same receipt content is registered already
            else:
                outcome.status = "registered"
        await self._operations.execute(RecordDocumentResultCommand(
            document_id=state["document_id"],
            processing_status=ProcessingStatus.PARTIAL if partial else ProcessingStatus.PROCESSED,
            document_type=DocumentType(outcome.document_type)), self._system(state))
        return {"outcome": outcome}

    # ---- helpers ---------------------------------------------------------------------------------

    async def _unprocessed(self, state: _State, part: str, code: str, text: str, status: ProcessingStatus,
                           document_type: DocumentType | None = None,
                           outcome_status: str = "failed") -> dict[str, Any]:
        outcome = state["outcome"]
        await self._record_unprocessed(state, part, code, text)
        await self._operations.execute(RecordDocumentResultCommand(
            document_id=state["document_id"], processing_status=status, document_type=document_type),
            self._system(state))
        outcome.status = outcome_status
        return {"outcome": outcome, "stop": True}

    async def _record_unprocessed(self, state: _State, part: str, code: str, text: str) -> None:
        state["outcome"].unprocessed.append({"part": part, "reason_code": code, "reason_text": text})
        await self._operations.execute(RecordUnprocessedCommand(
            document_id=state["document_id"], part=part, reason_code=code, reason_text=text), self._system(state))

    async def _progress(self, document_id: str, stage: str, detail: str | None) -> None:
        await self._events.publish(DomainEvent(EventType.PROGRESS,
                                               {"document_id": document_id, "stage": stage, "detail": detail}))

    @staticmethod
    def _pending(value: PendingValue) -> dict[str, Any]:
        return {"field": value.field, "line": value.item_position, "printed": value.printed, "reason": value.problem}

    @staticmethod
    def _system(state: _State) -> Context:
        return Context(Actor.SYSTEM, TriggerType.MESSAGE, state["message_id"])

"""Commands for what arrives in the chat (DL-23) and for Planning Mode output (FR-MOD-2)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

from app.application.operations.command_policy import CommandPolicy, Runner
from app.domain.models.enums import DocumentKind, DocumentType, ProcessingStatus


@dataclass(frozen=True, kw_only=True)
class RecordDocumentCommand:
    """Stores an input as a document (NFR-12): for a text message, its masked text. System only (DL-23)."""

    name: ClassVar[str] = "record_document"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    kind: DocumentKind = DocumentKind.TEXT
    message_id: str
    text: str


@dataclass(frozen=True, kw_only=True)
class RecordFileCommand:
    """A photo or PDF stored as received (FR-CAP-3): the document row, status `processing`. System only.

    The caller chose `document_id` because the file was stored under it first (ports.md storage keys)."""

    name: ClassVar[str] = "record_file"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    document_id: str
    kind: DocumentKind
    message_id: str
    storage_key: str
    mime_type: str
    size_bytes: int
    filename: str
    sha256: str


@dataclass(frozen=True, kw_only=True)
class RecordDocumentResultCommand:
    """What reading and extraction found: type, processing status, page report (data-schema.md `document`)."""

    name: ClassVar[str] = "record_document_result"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    document_id: str
    processing_status: ProcessingStatus
    document_type: DocumentType | None = None
    report: dict[str, Any] | None = None
    text: str | None = None        # a voice note's transcript, masked by the handler (FR-CAP-2, INV-10)


@dataclass(frozen=True, kw_only=True)
class RecordUnprocessedCommand:
    """An input, or part of one, that could not be processed (FR-ERR-1, agents.md §2 `read`/`split_failed`)."""

    name: ClassVar[str] = "record_unprocessed"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    document_id: str
    part: str                  # "whole" or "pages 9-12"
    reason_code: str
    reason_text: str


@dataclass(frozen=True, kw_only=True)
class DismissUnprocessedCommand:
    """The owner sets an unprocessed item aside (FR-ERR-2, operations.md §3 `dismiss_unprocessed`). Owner only."""

    name: ClassVar[str] = "dismiss_unprocessed"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.OWNER)
    unprocessed_id: str


@dataclass(frozen=True, kw_only=True)
class ResolveUnprocessedCommand:
    """The owner entered the data by hand (FR-ERR-2, DL-92, `resolve_unprocessed`). Owner only."""

    name: ClassVar[str] = "resolve_unprocessed"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.OWNER)
    unprocessed_id: str


@dataclass(frozen=True, kw_only=True)
class MarkUnprocessedRetriedCommand:
    """The open items of an input that was sent again or retried become `retried` (DL-93). System only."""

    name: ClassVar[str] = "mark_unprocessed_retried"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    document_id: str


@dataclass(frozen=True, kw_only=True)
class EndUnprocessedRetriesCommand:
    """DL-139: after 24 hours of provider failures an item is no longer retried automatically; it stays open for
    the owner's Retry or Dismiss. System only."""

    name: ClassVar[str] = "end_unprocessed_retries"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    unprocessed_id: str


@dataclass(frozen=True, kw_only=True)
class DiscardDocumentFileCommand:
    """A non-financial input is not kept (FR-CAP-4, DL-96): its document no longer points to a file. The caller
    deletes the bytes afterwards. System only."""

    name: ClassVar[str] = "discard_document_file"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    document_id: str


@dataclass(frozen=True, kw_only=True)
class SubmitPlanCommand:
    """A plan from Planning Mode (FR-MOD-2). Each step: `command` (an exact operation command as JSON),
    `description` (one readable line) and `depends_on` (earlier step ids). With `plan_id`, revises that draft."""

    name: ClassVar[str] = "submit_plan"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.PLANNER)
    message_id: str | None = None
    summary: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    plan_id: str | None = None

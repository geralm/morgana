"""Commands for what arrives in the chat (DL-23) and for Planning Mode output (FR-MOD-2)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

from app.domain.models.enums import DocumentKind, DocumentType, ProcessingStatus


@dataclass(frozen=True, kw_only=True)
class RecordDocumentCommand:
    """Stores an input as a document (NFR-12): for a text message, its masked text. System only (DL-23)."""

    name: ClassVar[str] = "record_document"
    kind: DocumentKind = DocumentKind.TEXT
    message_id: str
    text: str


@dataclass(frozen=True, kw_only=True)
class RecordFileCommand:
    """A photo or PDF stored as received (FR-CAP-3): the document row, status `processing`. System only.

    The caller chose `document_id` because the file was stored under it first (ports.md storage keys)."""

    name: ClassVar[str] = "record_file"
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
    document_id: str
    processing_status: ProcessingStatus
    document_type: DocumentType | None = None
    report: dict[str, Any] | None = None
    text: str | None = None        # a voice note's transcript, masked by the handler (FR-CAP-2, INV-10)


@dataclass(frozen=True, kw_only=True)
class RecordUnprocessedCommand:
    """An input, or part of one, that could not be processed (FR-ERR-1, agents.md §2 `read`/`split_failed`)."""

    name: ClassVar[str] = "record_unprocessed"
    document_id: str
    part: str                  # "whole" or "pages 9-12"
    reason_code: str
    reason_text: str


@dataclass(frozen=True, kw_only=True)
class SubmitPlanCommand:
    """A plan from Planning Mode, stored only; plan cards and execution arrive in Epic 10."""

    name: ClassVar[str] = "submit_plan"
    message_id: str | None = None
    summary: str
    steps: list[dict[str, Any]] = field(default_factory=list)

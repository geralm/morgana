from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.domain.models.enums import (
    DocumentKind,
    DocumentType,
    EvidenceKind,
    ProcessingStatus,
    UnprocessedStatus,
)


@dataclass(frozen=True, kw_only=True)
class Document:
    """Every received input, stored as received (data-schema.md §3 `document`, FR-CAP-3)."""

    id: str
    kind: DocumentKind
    message_id: str | None = None
    storage_key: str | None = None   # empty for text
    mime_type: str | None = None
    size_bytes: int | None = None
    filename: str | None = None
    sha256: str
    text: str | None = None          # masked (INV-10)
    document_type: DocumentType | None = None
    processing_status: ProcessingStatus = ProcessingStatus.RECEIVED
    report_json: dict[str, Any] | None = None
    received_at: datetime


@dataclass(frozen=True, kw_only=True)
class Evidence:
    """Support for a record: where in an input a value was read (data-schema.md §3 `evidence`, INV-4)."""

    id: str
    document_id: str
    movement_id: str
    item_id: str | None = None
    kind: EvidenceKind
    page: int | None = None
    field: str = "*"                 # supported field, e.g. "total", or "*" for the whole record
    source_text: str | None = None   # masked text as read (INV-10)
    created_at: datetime


@dataclass(frozen=True, kw_only=True)
class UnprocessedItem:
    """An input, or part of one, that failed processing (data-schema.md §3, FR-ERR-2)."""

    id: str
    document_id: str
    part: str                        # e.g. "pages 9-12", "whole"
    reason_code: str
    reason_text: str
    status: UnprocessedStatus = UnprocessedStatus.OPEN
    created_at: datetime
    updated_at: datetime
    attempts: int = 0                          # DL-139: provider failures of this input so far
    first_failed_at: datetime | None = None    # the first of them: retries stop 24 h later
    next_retry_at: datetime | None = None      # when the retry worker tries again; None = not retried automatically

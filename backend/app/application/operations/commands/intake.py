"""Commands for what arrives in the chat (DL-23) and for Planning Mode output (FR-MOD-2)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

from app.domain.models.enums import DocumentKind


@dataclass(frozen=True, kw_only=True)
class RecordDocumentCommand:
    """Stores an input as a document (NFR-12): for a text message, its masked text. System only (DL-23)."""

    name: ClassVar[str] = "record_document"
    kind: DocumentKind = DocumentKind.TEXT
    message_id: str
    text: str


@dataclass(frozen=True, kw_only=True)
class SubmitPlanCommand:
    """A plan from Planning Mode, stored only; plan cards and execution arrive in Epic 10."""

    name: ClassVar[str] = "submit_plan"
    message_id: str | None = None
    summary: str
    steps: list[dict[str, Any]] = field(default_factory=list)

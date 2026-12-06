from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class ParsedArtifact:
    """Text or a table, in page order (ports.md "Document reading"). Images are ignored in the MVP."""

    kind: Literal["text", "table"]
    page: int | None
    text: str                                  # tables as Markdown
    heading_level: int | None = None
    rows: list[list[str]] = field(default_factory=list)


@dataclass(frozen=True)
class PageStatus:
    page: int
    status: Literal["ok", "empty", "failed"]
    tool: str | None
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ParsedDocument:
    artifacts: list[ParsedArtifact]
    status: Literal["ok", "partial", "failed"]
    page_count: int | None
    pages: list[PageStatus]
    sha256: str
    warnings: list[str] = field(default_factory=list)

    def markdown(self) -> str:
        """The document as Markdown with page markers, for extraction."""
        parts: list[str] = []
        page: int | None = None
        for artifact in self.artifacts:
            if artifact.page != page and artifact.page is not None:
                page = artifact.page
                parts.append(f"<!-- page {page} -->")
            if artifact.kind == "text" and artifact.heading_level:
                parts.append("#" * artifact.heading_level + " " + artifact.text)
            else:
                parts.append(artifact.text)
        return "\n\n".join(parts)


class IDocumentParser(Protocol):
    """File → ordered artifacts + quality report (ports.md, AD-7). A document problem (password, damage)
    is `status="failed"` with a warning, never an error; an error means the reader itself is unusable."""

    async def parse(self, data: bytes, filename: str,
                    pages: tuple[int, int] | None = None) -> Result[ParsedDocument, ErrorDetail]: ...

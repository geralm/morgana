"""Output contract: what every loader yields.

Artifacts carry content and the source page only. Which tool produced them is
operational information and lives in the report.
"""
from dataclasses import dataclass, field
from typing import Literal


@dataclass(slots=True)
class ExtractionArtifact:
    page: int | None  # 1-based source page; None when the format has no pages


@dataclass(slots=True)
class TextArtifact(ExtractionArtifact):
    text: str
    kind: str = "paragraph"  # heading | paragraph | list_item | code | caption
    level: int | None = None  # heading level (section hierarchy)
    type: Literal["text"] = field(init=False, default="text")


@dataclass(slots=True)
class TableArtifact(ExtractionArtifact):
    rows: list[list[str]]  # first row is the header when known
    markdown: str
    type: Literal["table"] = field(init=False, default="table")


@dataclass(slots=True)
class ImageArtifact(ExtractionArtifact):
    image_bytes: bytes
    mime_type: str
    caption: str | None = None
    type: Literal["image"] = field(init=False, default="image")


@dataclass(slots=True)
class PageReport:
    page: int
    extractor: str | None  # None = blank page, nothing to extract
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ReportArtifact(ExtractionArtifact):
    """Always the last artifact of a document. Holds evidence, not a completeness claim."""
    file: str
    status: Literal["ok", "partial", "failed"]
    total_pages: int
    pages: list[PageReport]
    warnings: list[str] = field(default_factory=list)
    sha256: str | None = None
    type: Literal["report"] = field(init=False, default="report")


@dataclass(slots=True)
class IngestedDocument:
    """Convenience view of a whole document (see Ingester.extract_all)."""
    texts: list[TextArtifact]
    tables: list[TableArtifact]
    images: list[ImageArtifact]
    report: ReportArtifact
    artifacts: list[ExtractionArtifact]  # content in document order

    def to_markdown(self) -> str:
        parts = []
        for artifact in self.artifacts:
            if isinstance(artifact, TableArtifact):
                parts.append(artifact.markdown)
            elif isinstance(artifact, TextArtifact):
                if artifact.kind == "heading":
                    parts.append("#" * (artifact.level or 1) + " " + artifact.text)
                elif artifact.kind == "list_item":
                    parts.append("- " + artifact.text)
                elif artifact.kind == "code":
                    parts.append("```\n" + artifact.text + "\n```")
                else:
                    parts.append(artifact.text)
        return "\n\n".join(parts)


def table_markdown(rows: list[list[str]]) -> str:
    """Render table rows as a Markdown table (first row as header)."""
    width = max((len(r) for r in rows), default=0)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(c.replace("|", "\\|") for c in r) + " |" for r in rows]
    if lines:
        lines.insert(1, "|" + "---|" * width)
    return "\n".join(lines)

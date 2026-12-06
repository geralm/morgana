"""Basic validation: is a result acceptable, and the document status."""
from docingest.domain.models.artifacts import (
    ExtractionArtifact, PageReport, ReportArtifact, TableArtifact,
)
from docingest.domain.models.pages import EMPTY, NO_TABLES, PAGE_ERROR, RETRY_ON

# Page warnings that make the whole document "partial" instead of "ok".
DEGRADING = frozenset({EMPTY, PAGE_ERROR})


def accept(pages: list[PageReport]) -> bool:
    """A result is acceptable unless a page carries a retry-worthy warning."""
    return not any(RETRY_ON.intersection(page.warnings) for page in pages)


def ignore_blank_pages(pages: list[PageReport], blank: set[int]) -> None:
    """An empty result is expected on a blank page: not a problem."""
    for page in pages:
        if page.page in blank:
            page.warnings = [w for w in page.warnings if w != EMPTY]


def check_tables(pages: list[PageReport], artifacts: list[ExtractionArtifact],
                 table_pages: set[int]) -> None:
    """Structural check: the pre-analysis saw a table but none was extracted."""
    pages_with_tables = {a.page for a in artifacts if isinstance(a, TableArtifact)}
    for page in pages:
        if page.page in table_pages and page.page not in pages_with_tables:
            page.warnings.append(NO_TABLES)


def document_status(report: ReportArtifact, has_content: bool) -> str:
    """'ok' means no check failed. It never means 'extraction is complete'.

    Page coverage is guaranteed by construction: every requested page gets a
    PageReport, and a page a tool did not return is marked page_error.
    """
    extracted = any(page.extractor is not None for page in report.pages)
    if not has_content and (report.warnings or extracted):
        return "failed"   # something ran but nothing came out (all-blank stays "ok")
    if report.warnings or any(DEGRADING.intersection(p.warnings) for p in report.pages):
        return "partial"
    return "ok"

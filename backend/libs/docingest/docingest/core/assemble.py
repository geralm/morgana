"""Put extracted content back in source order and rejoin tables split by page breaks."""
from docingest.domain.models.artifacts import ExtractionArtifact, TableArtifact, table_markdown


def assemble(artifacts: list[ExtractionArtifact]) -> list[ExtractionArtifact]:
    """Order by page (the stable sort keeps the reading order inside a page), then merge
    a table that ends page N with a table that starts page N+1 when the column count
    matches. Docling emits one table per page (verified), so this rejoins them."""
    ordered = sorted(artifacts, key=lambda a: a.page or 0)
    result: list[ExtractionArtifact] = []
    table_end = 0  # last page reached by the table at result[-1]
    for i, artifact in enumerate(ordered):
        previous = result[-1] if result else None
        starts_page = i == 0 or ordered[i - 1].page != artifact.page
        if (isinstance(previous, TableArtifact) and isinstance(artifact, TableArtifact)
                and starts_page and artifact.page == table_end + 1
                and _width(previous) == _width(artifact)):
            _append_rows(previous, artifact)
        else:
            result.append(artifact)
        table_end = artifact.page or 0
    return result


def _append_rows(table: TableArtifact, continuation: TableArtifact) -> None:
    rows = continuation.rows
    if rows and rows[0] == table.rows[0]:
        rows = rows[1:]  # header repeated on the new page
    table.rows = table.rows + rows
    table.markdown = table_markdown(table.rows)


def _width(table: TableArtifact) -> int:
    return max((len(r) for r in table.rows), default=0)

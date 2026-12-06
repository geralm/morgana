"""LiteParse adapter: fast OCR for simple scanned pages."""
import asyncio
import statistics
from typing import AsyncIterator

from liteparse import LayoutBlock, LiteParse, ParsedPage, ParseResult

from docingest.domain.models.artifacts import (
    ExtractionArtifact, ImageArtifact, PageReport, ReportArtifact, TableArtifact, TextArtifact,
    table_markdown,
)
from docingest.domain.models.config import IngestConfig
from docingest.domain.models.pages import (
    EMPTY, LAYOUT_COMPLEX, LOW_CONFIDENCE, PAGE_ERROR, Extractor, PageRange,
)
from docingest.domain.ports.document_loader import IDocumentLoader

NAME = Extractor.LITEPARSE.value
SCAN_RASTER_COVERAGE = 0.5  # an image this large on an OCR'd page is the scan itself
MIN_IMAGE_COVERAGE = 0.01   # smaller images are logos/specks


class LiteParseLoader(IDocumentLoader):
    def __init__(self, config: IngestConfig):
        self._config = config

    async def extract(self, file_path: str,
                      pages: PageRange | None = None) -> AsyncIterator[ExtractionArtifact]:
        # target_pages is a constructor option, so one (cheap) parser per call.
        parser = LiteParse(
            target_pages=f"{pages[0]}-{pages[1]}" if pages else None,
            ocr_language=self._config.ocr_language,
            tessdata_path=str(self._config.tessdata_dir) if self._config.tessdata_dir else None,
            extract_blocks=True,
            extract_images=self._config.emit_images,
            continue_on_page_error=True,
            ocr_failure_fatal=False,
            quiet=True,
        )
        try:
            result = await asyncio.to_thread(parser.parse, file_path)
        except Exception as error:
            failed = range(pages[0], pages[1] + 1) if pages else []
            yield ReportArtifact(
                page=None, file=file_path, status="failed", total_pages=0,
                pages=[PageReport(p, NAME, [PAGE_ERROR]) for p in failed],
                warnings=[f"error:{type(error).__name__}:{error}"],
            )
            return

        # Pages LiteParse skipped with an error are absent here; the ingester marks
        # every page it asked for and did not get back as page_error.
        reports = []
        failed_pages = {e.page_num for e in result.page_errors}
        for page in result.pages:
            artifacts = _page_artifacts(page) + self._page_images(result, page)
            for artifact in artifacts:
                yield artifact
            warnings = self._page_warnings(page, artifacts, failed_pages)
            reports.append(PageReport(page.page_num, NAME, warnings))

        warnings = [f"image_errors:{result.image_error_count}"] if result.image_error_count else []
        yield ReportArtifact(
            page=None, file=file_path,
            status="partial" if failed_pages or warnings else "ok",
            total_pages=result.total_pages, pages=reports, warnings=warnings,
        )

    def _page_images(self, result: ParseResult, page: ParsedPage) -> list[ImageArtifact]:
        ocr_page = _ocr_confidences(page) != []
        images = []
        for image in result.images:
            if image.page != page.page_num or image.duplicate_of:
                continue
            coverage = image.bbox.width * image.bbox.height / (page.width * page.height)
            if coverage < MIN_IMAGE_COVERAGE or (ocr_page and coverage >= SCAN_RASTER_COVERAGE):
                continue
            images.append(ImageArtifact(page=page.page_num, image_bytes=image.bytes,
                                        mime_type=f"image/{image.format.replace('jpg', 'jpeg')}"))
        return images

    def _page_warnings(self, page: ParsedPage, artifacts: list[ExtractionArtifact],
                       failed_pages: set[int]) -> list[str]:
        warnings = []
        if page.page_num in failed_pages:
            warnings.append(PAGE_ERROR)
        if not any(isinstance(a, (TextArtifact, TableArtifact)) for a in artifacts):
            warnings.append(EMPTY)
        confidences = _ocr_confidences(page)
        if confidences and statistics.median(confidences) < self._config.min_ocr_confidence:
            warnings.append(LOW_CONFIDENCE)
        if any(b.kind in ("table", "grid_fallback") for b in page.blocks or []):
            warnings.append(LAYOUT_COMPLEX)  # LiteParse tables are unreliable (empty cells, false tables)
        return warnings


def _ocr_confidences(page: ParsedPage) -> list[float]:
    return [t.confidence for t in page.text_items if t.confidence is not None]


def _page_artifacts(page: ParsedPage) -> list[ExtractionArtifact]:
    if page.blocks is None:  # no layout blocks: fall back to the page markdown
        return [TextArtifact(page=page.page_num, text=page.markdown or page.text)]
    return [a for a in (_block_artifact(page.page_num, b) for b in page.blocks) if a]


def _block_artifact(page: int, block: LayoutBlock) -> ExtractionArtifact | None:
    if block.kind in ("heading", "paragraph", "list_item") and block.text:
        return TextArtifact(page=page, text=block.text, kind=block.kind, level=block.level)
    if block.kind in ("code", "grid_fallback") and block.lines:
        return TextArtifact(page=page, text="\n".join(block.lines), kind="code")
    if block.kind == "table" and block.rows is not None:
        rows = ([[c.text for c in block.header]] if block.header else []) + \
               [[c.text for c in row] for row in block.rows]
        return TableArtifact(page=page, rows=rows, markdown=table_markdown(rows))
    return None  # figure (images come from result.images), rule


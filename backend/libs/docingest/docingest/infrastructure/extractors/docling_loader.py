"""Docling adapter: digital PDFs, complex layouts, tables, figures, and non-PDF formats."""
import asyncio
from io import BytesIO
from typing import AsyncIterator

from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import OcrAutoOptions, PdfPipelineOptions
from docling.datamodel.settings import DEFAULT_PAGE_RANGE
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.doc import (
    CodeItem, DocItemLabel, DoclingDocument, ListItem, PictureItem, SectionHeaderItem,
    TableItem, TextItem, TitleItem,
)

from docingest.domain.models.artifacts import (
    ExtractionArtifact, ImageArtifact, PageReport, ReportArtifact, TableArtifact, TextArtifact,
)
from docingest.domain.models.config import IngestConfig
from docingest.domain.models.pages import EMPTY, PAGE_ERROR, Extractor, PageRange
from docingest.domain.ports.document_loader import IDocumentLoader

NAME = Extractor.DOCLING.value
SKIPPED_LABELS = {DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER}
STATUS = {ConversionStatus.SUCCESS: "ok", ConversionStatus.PARTIAL_SUCCESS: "partial"}


class DoclingLoader(IDocumentLoader):
    def __init__(self, config: IngestConfig):
        self._config = config
        pipeline_options = PdfPipelineOptions(
            do_ocr=config.docling_do_ocr,
            ocr_options=OcrAutoOptions(),
            generate_picture_images=config.emit_images,
            artifacts_path=config.docling_dir,
            document_timeout=config.timeout_s,
        )
        # Built once: models load on first use and stay in memory for every call.
        self._converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
        )

    async def extract(self, file_path: str,
                      pages: PageRange | None = None) -> AsyncIterator[ExtractionArtifact]:
        requested = range(pages[0], pages[1] + 1) if pages else []
        try:
            result = await asyncio.to_thread(
                self._converter.convert, file_path,
                raises_on_error=False, page_range=pages or DEFAULT_PAGE_RANGE,
            )
        except Exception as error:
            yield ReportArtifact(
                page=None, file=file_path, status="failed", total_pages=0,
                pages=[PageReport(p, NAME, [PAGE_ERROR]) for p in requested],
                warnings=[f"error:{type(error).__name__}:{error}"],
            )
            return

        artifacts = self._artifacts(result.document)
        for artifact in artifacts:
            yield artifact

        total_pages = result.input.page_count or 0
        converted = set(result.document.pages)      # page numbers stay absolute
        with_content = {a.page for a in artifacts}
        expected = requested or range(1, total_pages + 1)
        yield ReportArtifact(
            page=None, file=file_path,
            status=STATUS.get(result.status, "failed"),
            total_pages=total_pages,
            pages=[PageReport(page, NAME, _page_warnings(page, converted, with_content))
                   for page in expected],
            warnings=[f"{e.component_type.value}:{e.error_message}" for e in result.errors],
        )

    def _artifacts(self, doc: DoclingDocument) -> list[ExtractionArtifact]:
        """Convert Docling items, in reading order, into our artifacts."""
        artifacts = []
        for item, _level in doc.iterate_items(traverse_pictures=True):  # OCR text of scans lives inside pictures
            if getattr(item, "label", None) in SKIPPED_LABELS:
                continue  # running headers/footers
            artifact = self._to_artifact(item, doc)
            if artifact is not None:
                artifacts.append(artifact)
        return artifacts

    def _to_artifact(self, item, doc: DoclingDocument) -> ExtractionArtifact | None:
        page = item.prov[0].page_no if getattr(item, "prov", None) else None
        if isinstance(item, TableItem):
            rows = _table_rows(item, doc)
            if not rows:
                return None
            return TableArtifact(page=page, rows=rows, markdown=item.export_to_markdown(doc=doc))
        if isinstance(item, PictureItem):
            image = item.get_image(doc) if self._config.emit_images else None
            if image is None:
                return None
            buffer = BytesIO()
            image.save(buffer, format="PNG")
            return ImageArtifact(page=page, image_bytes=buffer.getvalue(), mime_type="image/png",
                                 caption=item.caption_text(doc) or None)
        if isinstance(item, TitleItem):
            return TextArtifact(page=page, text=item.text, kind="heading", level=1)
        if isinstance(item, SectionHeaderItem):
            return TextArtifact(page=page, text=item.text, kind="heading", level=item.level)
        if isinstance(item, ListItem):
            return TextArtifact(page=page, text=item.text, kind="list_item")
        if isinstance(item, CodeItem):
            return TextArtifact(page=page, text=item.text, kind="code")
        if isinstance(item, TextItem):
            kind = "caption" if item.label == DocItemLabel.CAPTION else "paragraph"
            return TextArtifact(page=page, text=item.text, kind=kind)
        return None  # groups, key-value regions, ...


def _page_warnings(page: int, converted: set[int], with_content: set[int | None]) -> list[str]:
    if page not in converted:
        return [PAGE_ERROR]
    if page not in with_content:
        return [EMPTY]
    return []


def _table_rows(item: TableItem, doc: DoclingDocument) -> list[list[str]]:
    frame = item.export_to_dataframe(doc=doc)
    header = [str(c) for c in frame.columns]
    body = [["" if v is None else str(v) for v in row] for row in frame.itertuples(index=False)]
    has_header = header and not all(h.isdigit() for h in header)  # 0..n = no real header
    return ([header] if has_header else []) + body

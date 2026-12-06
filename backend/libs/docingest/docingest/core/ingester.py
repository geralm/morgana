"""The pipeline.

PDF:          inspect pages -> choose one extractor -> extract the whole document
              (LiteParse struggled? Docling redoes it) -> validate -> assemble -> clean
Other format: whole file with the first configured extractor -> assemble -> clean
Always:       one ReportArtifact, yielded last.
"""
import asyncio
import contextlib
import hashlib
import logging
from typing import AsyncIterator, Callable, NamedTuple

from docingest.core.assemble import assemble
from docingest.core.clean import clean
from docingest.core.router import choose, upgrade_for
from docingest.core.validate import accept, check_tables, document_status, ignore_blank_pages
from docingest.domain.models.artifacts import (
    ExtractionArtifact, ImageArtifact, IngestedDocument, PageReport, ReportArtifact,
    TableArtifact, TextArtifact,
)
from docingest.domain.models.config import IngestConfig
from docingest.domain.models.pages import PAGE_ERROR, Extractor, PageProfile, PageRange
from docingest.domain.ports.document_loader import IDocumentLoader

log = logging.getLogger("docingest")


class Extraction(NamedTuple):
    """What one extractor produced for the document."""
    artifacts: list[ExtractionArtifact]
    pages: list[PageReport]
    warnings: list[str]


class Ingester(IDocumentLoader):
    def __init__(self, config: IngestConfig, loaders: dict[Extractor, IDocumentLoader],
                 inspect_pdf: Callable[[str], list[PageProfile]]):
        self._config = config
        self._loaders = loaders
        self._inspect_pdf = inspect_pdf
        self._extractors = [Extractor(name) for name in config.extractors]
        # Shared by every document this Ingester reads: conversions are what use the memory.
        self._reads = (asyncio.Semaphore(config.max_parallel_reads)
                       if config.max_parallel_reads else contextlib.nullcontext())

    async def extract(self, file_path: str,
                      pages: PageRange | None = None) -> AsyncIterator[ExtractionArtifact]:
        # The report is filled while the document is processed and yielded last.
        report = ReportArtifact(page=None, file=file_path, status="ok", total_pages=0, pages=[])
        has_content = False
        try:
            if _is_pdf(file_path):
                artifacts = self._extract_pdf(file_path, pages, report)
            else:
                artifacts = self._extract_other_format(file_path, report)
            async for artifact in artifacts:
                has_content = True
                yield artifact
        except Exception as error:  # a document problem is reported, not raised
            log.exception("extraction failed for %s", file_path)
            report.warnings.append(f"error:{type(error).__name__}:{error}")

        report.status = document_status(report, has_content)
        report.sha256 = await asyncio.to_thread(_sha256, file_path)
        yield report

    async def extract_all(self, file_path: str, pages: PageRange | None = None) -> IngestedDocument:
        """Convenience: the whole document at once."""
        artifacts, report = await _collect(self.extract(file_path, pages))
        return IngestedDocument(
            texts=[a for a in artifacts if isinstance(a, TextArtifact)],
            tables=[a for a in artifacts if isinstance(a, TableArtifact)],
            images=[a for a in artifacts if isinstance(a, ImageArtifact)],
            report=report,
            artifacts=artifacts,
        )

    # ---------- PDF ----------

    async def _extract_pdf(self, file_path: str, pages: PageRange | None,
                           report: ReportArtifact) -> AsyncIterator[ExtractionArtifact]:
        # 1. Inspect every page (cheap, no OCR).
        profiles = await asyncio.to_thread(self._inspect_pdf, file_path)
        report.total_pages = len(profiles)
        if self._config.max_pages and len(profiles) > self._config.max_pages:
            report.warnings.append(f"too_many_pages:{len(profiles)}")
            return
        if pages:
            profiles = [p for p in profiles if pages[0] <= p.page <= pages[1]]
        expected = [p.page for p in profiles]
        blank = {p.page for p in profiles if p.is_blank}

        # 2. One extractor for the whole document.
        extractor = choose(profiles, self._extractors)
        log.debug("%s -> %s", file_path, extractor.value)
        result = await self._run(extractor, file_path, pages, expected, blank)

        # 3. LiteParse struggled (tables, empty or failed pages): Docling redoes it.
        upgrade = upgrade_for(extractor, self._extractors)
        if upgrade and not accept(result.pages):
            retry = await self._run(upgrade, file_path, pages, expected, blank)
            if retry.artifacts:
                _keep_history(extractor, rejected=result, kept=retry)
                result = retry

        # 4. Validate, then hand the content out.
        check_tables(result.pages, result.artifacts,
                     table_pages={p.page for p in profiles if p.has_tables})
        report.pages = result.pages
        report.warnings += result.warnings
        for artifact in self._finish(result.artifacts):
            yield artifact

    async def _run(self, extractor: Extractor, file_path: str, pages: PageRange | None,
                   expected: list[int], blank: set[int]) -> Extraction:
        """Run one extractor and make sure every expected page has a report."""
        artifacts, loader_report = await self._load(extractor, file_path, pages)
        reported = {p.page: p for p in loader_report.pages} if loader_report else {}
        page_reports = [reported.get(page) or PageReport(page, extractor.value, [PAGE_ERROR])
                        for page in expected]  # a page the tool did not return is an error
        ignore_blank_pages(page_reports, blank)
        return Extraction(artifacts, page_reports, _loader_warnings(extractor, loader_report))

    # ---------- other formats: whole file ----------

    async def _extract_other_format(self, file_path: str,
                                    report: ReportArtifact) -> AsyncIterator[ExtractionArtifact]:
        extractor = self._extractors[0]
        artifacts, loader_report = await self._load(extractor, file_path)
        report.warnings += _loader_warnings(extractor, loader_report)
        if loader_report:
            report.total_pages = loader_report.total_pages
            report.pages = loader_report.pages
        for artifact in self._finish(artifacts):
            yield artifact

    # ---------- shared ----------

    async def _load(self, extractor: Extractor, file_path: str, pages: PageRange | None = None
                    ) -> tuple[list[ExtractionArtifact], ReportArtifact | None]:
        async with self._reads:
            return await _collect(self._loaders[extractor].extract(file_path, pages))

    def _finish(self, artifacts: list[ExtractionArtifact]) -> list[ExtractionArtifact]:
        artifacts = assemble(artifacts)
        return clean(artifacts) if self._config.clean else artifacts


def _keep_history(extractor: Extractor, rejected: Extraction, kept: Extraction) -> None:
    """Show on each page why the first result was replaced, e.g. "liteparse:layout_complex"."""
    history = {p.page: [f"{extractor.value}:{w}" for w in p.warnings] for p in rejected.pages}
    for page in kept.pages:
        page.warnings = history.get(page.page, []) + page.warnings


async def _collect(stream: AsyncIterator[ExtractionArtifact]
                   ) -> tuple[list[ExtractionArtifact], ReportArtifact | None]:
    """Split a loader's output into its content and its report."""
    artifacts, report = [], None
    async for artifact in stream:
        if isinstance(artifact, ReportArtifact):
            report = artifact
        else:
            artifacts.append(artifact)
    return artifacts, report


def _loader_warnings(extractor: Extractor, report: ReportArtifact | None) -> list[str]:
    """A loader's document-level warnings, prefixed with its name. A failure is never silent."""
    if report is None:
        return [f"{extractor.value}:no_report"]
    warnings = report.warnings or ([f"status:{report.status}"] if report.status != "ok" else [])
    return [f"{extractor.value}:{w}" for w in warnings]


def _is_pdf(file_path: str) -> bool:
    with open(file_path, "rb") as file:
        return b"%PDF-" in file.read(1024)


def _sha256(file_path: str) -> str | None:
    try:
        digest = hashlib.sha256()
        with open(file_path, "rb") as file:
            for chunk in iter(lambda: file.read(1 << 20), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None

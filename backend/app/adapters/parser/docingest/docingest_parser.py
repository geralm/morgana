from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path
from typing import Any

from app.application.settings.ocr_language_source import OcrLanguageSource
from app.ports.document_parser import PageStatus, ParsedArtifact, ParsedDocument
from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app.reader")


class DocingestParser:
    """`IDocumentParser` on the owner's docingest library (AD-7, ports.md "Document reading").

    The ingester is built at startup (`start`, fail fast when models are missing) with
    `IngestConfig(ocr_language=<first setting code>, models_dir, emit_images=False, max_pages=30,
    max_parallel_reads=1)` (DL-55, DL-57), and rebuilt when the OCR language setting changes.
    docingest is imported only here, so environments without the `reader` extra still run.
    """

    MAX_PAGES = 30

    def __init__(self, models_dir: Path | None, languages: OcrLanguageSource) -> None:
        self._models_dir = models_dir
        self._languages = languages
        self._ingester: Any = None
        self._language: str | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> Result[None, ErrorDetail]:
        """Builds the ingester now; a missing package or model is a clear error for the log (AD-7)."""
        if self._models_dir is None:
            return self._unavailable("APP_MODELS_DIR is not set: document reading is off.")
        return await self._ingester_for(await self._languages.current())

    async def parse(self, data: bytes, filename: str,
                    pages: tuple[int, int] | None = None) -> Result[ParsedDocument, ErrorDetail]:
        if self._models_dir is None:
            return self._unavailable("Document reading is not available in this installation.")
        ready = await self._ingester_for(await self._languages.current())
        if not ready.is_success:
            return ready.propagate()
        suffix = Path(filename).suffix.lower() or ".pdf"
        with tempfile.TemporaryDirectory(prefix="reader-") as folder:
            path = Path(folder) / f"document{suffix}"
            await asyncio.to_thread(path.write_bytes, data)
            try:
                document = await self._ingester.extract_all(str(path), pages)
            except Exception as error:  # noqa: BLE001 — docingest reports document problems; this is the tool failing
                _logger.warning("reader_failed", extra={"fields": {"type": type(error).__name__}})
                return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("reader_failed", "The document reader failed."))
        return Result.ok(self._map(document))

    async def _ingester_for(self, language: str) -> Result[None, ErrorDetail]:
        async with self._lock:
            if self._ingester is not None and language == self._language:
                return Result.ok(None)
            try:
                from docingest import IngestConfig, create_ingester

                config = IngestConfig(ocr_language=language, models_dir=self._models_dir, emit_images=False,
                                      max_pages=self.MAX_PAGES, max_parallel_reads=1)
                self._ingester = await asyncio.to_thread(create_ingester, config)
            except (ImportError, RuntimeError) as error:
                return self._unavailable(str(error))
            self._language = language
            _logger.info("reader_ready", extra={"fields": {"ocr_language": language}})
            return Result.ok(None)

    def _map(self, document: Any) -> ParsedDocument:
        from docingest import TableArtifact, TextArtifact

        artifacts: list[ParsedArtifact] = []
        for artifact in document.artifacts:
            if isinstance(artifact, TableArtifact):
                artifacts.append(ParsedArtifact("table", artifact.page, artifact.markdown, rows=artifact.rows))
            elif isinstance(artifact, TextArtifact):
                level = (artifact.level or 1) if artifact.kind == "heading" else None
                text = f"- {artifact.text}" if artifact.kind == "list_item" else artifact.text
                artifacts.append(ParsedArtifact("text", artifact.page, text, heading_level=level))
        report = document.report
        pages = [PageStatus(p.page, self._page_status(p.warnings), p.extractor, list(p.warnings)) for p in report.pages]
        return ParsedDocument(artifacts=artifacts, status=report.status, page_count=report.total_pages or None,
                              pages=pages, sha256=report.sha256 or "", warnings=list(report.warnings))

    @staticmethod
    def _page_status(warnings: list[str]) -> str:
        if any(w.endswith("page_error") for w in warnings):
            return "failed"
        if any(w.endswith("empty") for w in warnings):
            return "empty"
        return "ok"

    @staticmethod
    def _unavailable(reason: str) -> Result[None, ErrorDetail]:
        return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("reader_unavailable", reason))

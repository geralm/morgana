from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class IngestConfig:
    # Tools that may be used. ["docling"] or ["liteparse"] = single-tool mode.
    # Non-PDF files go to the first one.
    extractors: list[str] = field(default_factory=lambda: ["docling", "liteparse"])
    clean: bool = True
    ocr_language: str = "eng"           # ISO 639-3 (Tesseract code)
    models_dir: Path | str | None = None  # provisioned models; enables offline mode
    docling_do_ocr: bool = True         # OCR bitmaps (scans, text inside figures)
    min_ocr_confidence: float = 0.6
    max_pages: int | None = None        # reject larger documents
    timeout_s: float | None = None      # per Docling conversion
    emit_images: bool = True
    max_parallel_reads: int | None = None  # tool runs at once per Ingester (memory bound); None = no limit

    @property
    def tessdata_dir(self) -> Path | None:
        return Path(self.models_dir) / "tessdata" if self.models_dir else None

    @property
    def docling_dir(self) -> Path | None:
        return Path(self.models_dir) / "docling" if self.models_dir else None

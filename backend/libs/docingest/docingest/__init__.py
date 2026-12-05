"""docingest: local document ingestion for RAG / GraphRAG.

    from docingest import create_ingester, IngestConfig

    ingester = create_ingester(IngestConfig(ocr_language="spa", models_dir="/opt/models"))
    async for artifact in ingester.extract("invoice.pdf"):
        ...
    doc = await ingester.extract_all("invoice.pdf")
"""
from docingest.core.ingester import Ingester
from docingest.domain.models.artifacts import (
    ExtractionArtifact, ImageArtifact, IngestedDocument, PageReport, ReportArtifact,
    TableArtifact, TextArtifact,
)
from docingest.domain.models.config import IngestConfig
from docingest.domain.models.pages import Extractor
from docingest.domain.ports.document_loader import IDocumentLoader
from docingest.domain.ports.document_reader import IDocumentReader

__all__ = [
    "create_ingester", "Ingester", "IngestConfig", "IDocumentLoader", "IDocumentReader",
    "IngestedDocument",
    "ExtractionArtifact", "TextArtifact", "TableArtifact", "ImageArtifact",
    "ReportArtifact", "PageReport",
]


def create_ingester(config: IngestConfig | None = None) -> Ingester:
    """Build a ready Ingester. Raises RuntimeError if the environment is not usable."""
    # Infrastructure is imported here so `core` never depends on it.
    from docingest.infrastructure import provisioning

    config = config or IngestConfig()
    provisioning.check_environment(config)
    if config.models_dir:
        provisioning.enable_offline_mode()

    from docingest.infrastructure.inspector import inspect_pdf

    loaders: dict[Extractor, IDocumentLoader] = {}
    if Extractor.DOCLING.value in config.extractors:
        from docingest.infrastructure.extractors.docling_loader import DoclingLoader
        loaders[Extractor.DOCLING] = DoclingLoader(config)
    if Extractor.LITEPARSE.value in config.extractors:
        from docingest.infrastructure.extractors.liteparse_loader import LiteParseLoader
        loaders[Extractor.LITEPARSE] = LiteParseLoader(config)
    return Ingester(config, loaders, inspect_pdf)

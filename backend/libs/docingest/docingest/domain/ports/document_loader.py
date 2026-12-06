from abc import ABC, abstractmethod
from typing import AsyncIterator

from docingest.domain.models.artifacts import ExtractionArtifact
from docingest.domain.models.pages import PageRange


class IDocumentLoader(ABC):
    """The single contract of the module.

    Implemented by every tool adapter (Docling, LiteParse, ...) and by the
    Ingester that combines them.
    """

    @abstractmethod
    def extract(
        self,
        file_path: str,
        pages: PageRange | None = None,
    ) -> AsyncIterator[ExtractionArtifact]:
        """
        Lazily extracts artifacts from a document, in page order.

        Args:
            file_path: document to read.
            pages: optional (first, last) 1-based inclusive range. None = whole document.

        Yields:
            TextArtifact, TableArtifact, ImageArtifact,
            and exactly one ReportArtifact, always last.
        """
        ...

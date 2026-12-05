from typing import Protocol

from docingest.domain.models.artifacts import IngestedDocument


class IDocumentReader(Protocol):
    """Reads a whole document at once.

    The Ingester satisfies it, and so do the readers in infrastructure/readers/,
    so a caller can swap them per file type without knowing which one it got.
    """

    async def extract_all(self, file_path: str) -> IngestedDocument: ...

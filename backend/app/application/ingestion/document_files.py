from __future__ import annotations

from dataclasses import dataclass

from app.ports.persistence import IUnitOfWorkFactory
from app.ports.storage import IStorageProvider
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class DocumentFile:
    data: bytes
    mime_type: str
    filename: str


class DocumentFiles:
    """The original file of a document, as received (FR-CAP-3, NFR-12: evidence opens the photo or PDF)."""

    def __init__(self, units: IUnitOfWorkFactory, storage: IStorageProvider) -> None:
        self._units = units
        self._storage = storage

    async def original(self, document_id: str) -> Result[DocumentFile, ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.documents.get(document_id)
        if not found.is_success:
            return found
        document = found.value
        if document is None or not document.storage_key:   # text messages have no file
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "This document has no file.",
                                                                {"id": document_id}))
        data = await self._storage.get(document.storage_key)
        if not data.is_success:
            return data
        return Result.ok(DocumentFile(data.value, document.mime_type or "application/octet-stream",
                                      document.filename or document.id))

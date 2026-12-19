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


@dataclass(frozen=True)
class AttachedFile:
    id: str
    filename: str
    mime_type: str
    kind: str
    kept: bool = True          # False: a non-financial input whose file was deleted (FR-CAP-4, DL-96)
    size_bytes: int | None = None   # shown on the chat's file card (DL-184)


class DocumentFiles:
    """The original file of a document, as received (FR-CAP-3, NFR-12: evidence opens the photo or PDF)."""

    def __init__(self, units: IUnitOfWorkFactory, storage: IStorageProvider) -> None:
        self._units = units
        self._storage = storage

    async def attached(self, document_ids: list[str]) -> Result[dict[str, AttachedFile], ErrorDetail]:
        """The files among these documents (text messages have none), for the chat's attachments."""
        found: dict[str, AttachedFile] = {}
        async with self._units.read() as uow:
            for document_id in dict.fromkeys(document_ids):
                document = await uow.documents.get(document_id)
                if not document.is_success:
                    return document.propagate()
                d = document.value
                if d is not None and (d.storage_key or d.filename):
                    found[d.id] = AttachedFile(d.id, d.filename or d.id, d.mime_type or "", d.kind.value,
                                               kept=bool(d.storage_key), size_bytes=d.size_bytes)
        return Result.ok(found)

    async def original(self, document_id: str) -> Result[DocumentFile, ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.documents.get(document_id)
        if not found.is_success:
            return found.propagate()
        document = found.value
        if document is None or not document.storage_key:   # text messages have no file
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "This document has no file.",
                                                                {"id": document_id}))
        data = await self._storage.get(document.storage_key)
        if not data.is_success:
            return data.propagate()
        return Result.ok(DocumentFile(data.value, document.mime_type or "application/octet-stream",
                                      document.filename or document.id))

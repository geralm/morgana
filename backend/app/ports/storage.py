"""File storage port (ports.md §Files). Keys: `documents/{yyyy}/{mm}/{document_id}{ext}`, `exports/{id}.xlsx`."""
from __future__ import annotations

from typing import Protocol

from app.shared.result import ErrorDetail, Result


class IStorageProvider(Protocol):
    async def put(self, key: str, data: bytes, mime_type: str) -> Result[None, ErrorDetail]: ...

    async def get(self, key: str) -> Result[bytes, ErrorDetail]: ...

    async def delete(self, key: str) -> Result[None, ErrorDetail]:
        """Purge only (INV-8)."""
        ...

    async def exists(self, key: str) -> Result[bool, ErrorDetail]: ...

from __future__ import annotations

from typing import Any

from app.domain.models.enums import UnprocessedStatus
from app.domain.models.filter import Filter, FilterOp
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result


class UnprocessedQueries:
    """The unprocessed list (FR-ERR-2, api.md `GET /unprocessed`): each item with the input it belongs to."""

    def __init__(self, units: IUnitOfWorkFactory) -> None:
        self._units = units

    async def list(self, status: UnprocessedStatus | None = UnprocessedStatus.OPEN) -> Result[list[dict[str, Any]], ErrorDetail]:
        """Newest first; `status=None` lists every item."""
        where = Filter.all() if status is None else Filter.where(status=status)
        async with self._units.read() as uow:
            found = await uow.unprocessed.find(where, order_by=["-created_at"])
            if not found.is_success:
                return found
            ids = sorted({i.document_id for i in found.value})
            documents = await uow.documents.find(Filter.all().and_("id", FilterOp.IN, ids)) if ids else Result.ok([])
            if not documents.is_success:
                return documents
        by_id = {d.id: d for d in documents.value}
        return Result.ok([self._row(i, by_id.get(i.document_id)) for i in found.value])

    async def item(self, unprocessed_id: str) -> Result[dict[str, Any] | None, ErrorDetail]:
        listed = await self.list(None)
        return listed if not listed.is_success else Result.ok(next((r for r in listed.value if r["id"] == unprocessed_id), None))

    async def open_count(self) -> Result[int, ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.unprocessed.find(Filter.where(status=UnprocessedStatus.OPEN))
        return found if not found.is_success else Result.ok(len(found.value))

    @staticmethod
    def _row(item: Any, document: Any) -> dict[str, Any]:
        return {"id": item.id, "document_id": item.document_id, "part": item.part, "reason_code": item.reason_code,
                "reason_text": item.reason_text, "status": item.status.value, "created_at": item.created_at,
                "updated_at": item.updated_at, "filename": document.filename if document else None,
                "kind": document.kind.value if document else None,
                "message_id": document.message_id if document else None,
                "has_file": bool(document and document.storage_key)}

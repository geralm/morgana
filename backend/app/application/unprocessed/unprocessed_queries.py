from __future__ import annotations

from typing import Any

from app.domain.models.enums import UnprocessedStatus
from app.domain.models.filter import Filter, FilterOp
from app.ports.read_views import IReadViews, IUnprocessedReads
from app.shared.result import ErrorDetail, Result


class UnprocessedQueries:
    """The unprocessed list (FR-ERR-2, api.md `GET /unprocessed`): each item with the input it belongs to."""

    def __init__(self, units: IReadViews[IUnprocessedReads]) -> None:
        self._units = units

    async def list(self, status: UnprocessedStatus | None = UnprocessedStatus.OPEN) -> Result[list[dict[str, Any]], ErrorDetail]:
        """Newest first; `status=None` lists every item."""
        where = Filter.all() if status is None else Filter.where(status=status)
        async with self._units.read() as uow:
            found = await uow.unprocessed.find(where, order_by=["-created_at"])
            if not found.is_success:
                return found.propagate()
            ids = sorted({i.document_id for i in found.value})
            documents = await uow.documents.find(Filter.all().and_("id", FilterOp.IN, ids)) if ids else Result.ok([])
            if not documents.is_success:
                return documents.propagate()
        by_id = {d.id: d for d in documents.value}
        return Result.ok([self._row(i, by_id.get(i.document_id)) for i in found.value])

    async def notice(self, document_ids: list[str]) -> Result[dict[str, Any] | None, ErrorDetail]:
        """FR-ERR-3: the open items of these inputs as a fixed chat attachment, shown under the reply whatever the
        model wrote; None when everything was processed."""
        if not document_ids:
            return Result.ok(None)
        listed = await self.list()
        if not listed.is_success:
            return listed.propagate()
        wanted = set(document_ids)
        items = [{"unprocessed_id": r["id"], "filename": r["filename"], "part": r["part"],
                  "reason_code": r["reason_code"], "reason_text": r["reason_text"], "has_file": r["has_file"]}
                 for r in sorted(listed.value, key=self._order) if r["document_id"] in wanted]
        return Result.ok({"type": "unprocessed", "items": items} if items else None)

    async def item(self, unprocessed_id: str) -> Result[dict[str, Any] | None, ErrorDetail]:
        listed = await self.list(None)
        return listed if not listed.is_success else Result.ok(next((r for r in listed.value if r["id"] == unprocessed_id), None))

    async def open_count(self) -> Result[int, ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.unprocessed.find(Filter.where(status=UnprocessedStatus.OPEN))
        return found if not found.is_success else Result.ok(len(found.value))

    @staticmethod
    def _order(row: dict[str, Any]) -> tuple[Any, ...]:
        """Input by input, pages in page order ("page 9" before "page 10")."""
        part = str(row["part"])
        page = int(part.removeprefix("page ")) if part.startswith("page ") and part[5:].isdigit() else 0
        return (row["created_at"], row["document_id"], page)

    @staticmethod
    def _row(item: Any, document: Any) -> dict[str, Any]:
        return {"id": item.id, "document_id": item.document_id, "part": item.part, "reason_code": item.reason_code,
                "reason_text": item.reason_text, "status": item.status.value, "created_at": item.created_at,
                "updated_at": item.updated_at, "filename": document.filename if document else None,
                "kind": document.kind.value if document else None,
                "message_id": document.message_id if document else None,
                "has_file": bool(document and document.storage_key)}

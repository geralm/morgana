from __future__ import annotations

from urllib.parse import quote

from fastapi.responses import Response

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.application.ingestion.document_files import DocumentFiles


class DocumentsController:
    """`GET /api/documents/{id}/file` (api.md §2): the original photo or PDF, owner session only."""

    def __init__(self, files: DocumentFiles, mapper: ResultHttpMapper) -> None:
        self._files = files
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/documents", tags=["documents"])
        self.router.add_api_route("/{document_id}/file", self.file, methods=["GET"], response_model=None)

    async def file(self, document_id: str) -> Response:
        found = await self._files.original(document_id)
        if not found.is_success:
            return self._mapper.to_response(found)
        f = found.value
        return Response(f.data, media_type=f.mime_type, headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(f.filename)}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",   # the type was checked from the bytes at upload (DL-57)
        })

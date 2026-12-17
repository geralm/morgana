from __future__ import annotations

import os
import tempfile

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.backup_schemas import Purged, PurgePreview
from app.api.session_cookie import SessionCookie
from app.application.export.full_export import FullExport
from app.application.operations.account_purge import AccountPurge
from app.application.operations.context import Context
from app.domain.models.enums import Actor, TriggerType
from app.shared.clock import Clock
from app.shared.result import Result


class PrepareBody(BaseModel):
    scope: str = Field(pattern="^account$")   # DL-152: only the account scope so far (Epic 13 adds the others)


class ConfirmBody(BaseModel):
    confirm: str = Field(max_length=40)


class PurgeController:
    """`POST /api/purge/prepare`, `POST /api/purge/{id}/confirm` (api.md: the only route that executes a purge,
    FR-DEL-2) and `GET /api/full-export` (NFR-7, FR-DEL-5): the whole account's data as a zip."""

    def __init__(self, purge: AccountPurge, export: FullExport, cookie: SessionCookie, clock: Clock,
                 mapper: ResultHttpMapper) -> None:
        self._purge = purge
        self._export = export
        self._cookie = cookie
        self._clock = clock
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api", tags=["purge"])
        self.router.add_api_route("/purge/prepare", self.prepare, methods=["POST"], response_model=PurgePreview)
        self.router.add_api_route("/purge/{purge_id}/confirm", self.confirm, methods=["POST"], response_model=Purged)
        self.router.add_api_route("/full-export", self.full_export, methods=["GET"], response_model=None)

    async def prepare(self, body: PrepareBody) -> JSONResponse:
        return self._mapper.to_response(await self._purge.prepare())

    async def confirm(self, purge_id: str, body: ConfirmBody, request: Request) -> Response:
        done = await self._purge.confirm(purge_id, body.confirm,
                                         Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD, purge_id))
        response = self._mapper.to_response(done if not done.is_success else Result.ok({"deleted": True}))
        if done.is_success:
            self._cookie.clear(response, request)
        return response

    async def full_export(self) -> Response:
        handle, path = tempfile.mkstemp(suffix=".zip")
        with os.fdopen(handle, "wb") as out:
            written = await self._export.write(out)
        if not written.is_success:
            os.unlink(path)
            return self._mapper.to_response(written)
        # DL-171: a backup is the DL-157 zip under its own extension, so it reads as Morgana's; restore accepts
        # .mor and .zip alike. Sent as octet-stream so no browser renames it to .zip.
        name = f"morgana-backup-{self._clock.now().date().isoformat()}.mor"
        return FileResponse(path, media_type="application/octet-stream", filename=name,
                            background=BackgroundTask(os.unlink, path))

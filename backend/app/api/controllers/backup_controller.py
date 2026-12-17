from __future__ import annotations

from fastapi import File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.api.backup_uploads import BackupUploads
from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.backup_schemas import Restored, RestorePreview
from app.api.schemas.setup_schemas import SetupStatus
from app.api.session_cookie import SessionCookie
from app.application.auth.account_service import AccountService
from app.application.auth.session_issuer import SessionIssuer
from app.application.operations.backup_restore import BackupRestore
from app.application.operations.context import Context
from app.application.setup.setup_service import SetupService
from app.domain.models.enums import Actor, TriggerType
from app.shared.result import Result


class RestoreConfirmBody(BaseModel):
    confirm: str = Field(max_length=40)


class BackupController:
    """Restoring a backup (DL-157): `POST /api/setup/restore` at first setup (open before setup, like creating the
    owner; logs the owner in), and from Settings `POST /api/restore/prepare` then `POST /api/restore/{id}/confirm`.
    The backup itself is downloaded from `GET /api/full-export`."""

    def __init__(self, restore: BackupRestore, uploads: BackupUploads, setup: SetupService, auth: SessionIssuer,
                 cookie: SessionCookie, account: AccountService, mapper: ResultHttpMapper) -> None:
        self._restore = restore
        self._account = account
        self._uploads = uploads
        self._setup = setup
        self._auth = auth
        self._cookie = cookie
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api", tags=["backup"])
        self.router.add_api_route("/setup/restore", self.at_setup, methods=["POST"], response_model=SetupStatus, status_code=201)
        self.router.add_api_route("/restore/prepare", self.prepare, methods=["POST"], response_model=RestorePreview)
        self.router.add_api_route("/restore/{restore_id}/confirm", self.confirm, methods=["POST"], response_model=Restored)

    async def at_setup(self, request: Request, file: UploadFile = File(...), email: str = Form(max_length=254),
                       password: str = Form(max_length=200),
                       terms_version: str | None = Form(default=None, max_length=10)) -> Response:
        saved = await self._uploads.save(file)
        if not saved.is_success:
            return self._mapper.to_response(saved)
        opener, cleanup = saved.value
        try:
            restored = await self._restore.at_setup(opener, email, password, self._setup.is_complete)
        finally:
            cleanup()
        if not restored.is_success:
            return self._mapper.to_response(restored)
        if terms_version:   # DL-177: creating the account accepts the Terms of Use shown
            accepted = await self._account.accept_terms(restored.value.id, terms_version)
            if not accepted.is_success:
                return self._mapper.to_response(accepted)
        issued = await self._auth.issue(restored.value.id, request.headers.get("user-agent"))
        if not issued.is_success:
            return self._mapper.to_response(issued)
        response = self._mapper.to_response(await self._setup.status(), success_status=201)
        self._cookie.set(response, request, issued.value)
        return response

    async def prepare(self, file: UploadFile = File(...)) -> JSONResponse:
        saved = await self._uploads.save(file)
        if not saved.is_success:
            return self._mapper.to_response(saved)
        opener, cleanup = saved.value
        return self._mapper.to_response(await self._restore.prepare(opener, cleanup))

    async def confirm(self, restore_id: str, body: RestoreConfirmBody) -> JSONResponse:
        done = await self._restore.confirm(restore_id, body.confirm,
                                           Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD, restore_id))
        return self._mapper.to_response(done if not done.is_success else Result.ok({"restored": True}))

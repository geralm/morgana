from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.auth_schemas import CurrentUserView, PasswordChanged
from app.application.auth.account_service import AccountService
from app.domain.models.access import User
from app.shared.result import Result


class MeBody(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    display_name: str | None = Field(default=None, max_length=80)
    current_password: str | None = Field(default=None, max_length=1024)   # needed to change the email


class TermsBody(BaseModel):
    version: str = Field(min_length=10, max_length=10)


class PasswordBody(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


class MeController:
    """`/api/me` (DL-173): the logged-in user's own email, display name and password (Settings › Profile and login).
    `/api/accounts` is the money accounts; this is the person."""

    def __init__(self, account: AccountService, mapper: ResultHttpMapper) -> None:
        self._account = account
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/me", tags=["me"])
        self.router.add_api_route("", self.get, methods=["GET"], response_model=CurrentUserView)
        self.router.add_api_route("", self.update, methods=["PATCH"], response_model=CurrentUserView)
        self.router.add_api_route("/password", self.password, methods=["POST"], response_model=PasswordChanged)
        self.router.add_api_route("/terms", self.terms, methods=["POST"], response_model=CurrentUserView)

    async def get(self, request: Request) -> JSONResponse:
        return self._view(await self._account.get(request.state.session))

    async def update(self, body: MeBody, request: Request) -> JSONResponse:
        return self._view(await self._account.update(request.state.session, body.email, body.display_name,
                                                     "display_name" in body.model_fields_set, body.current_password))

    async def terms(self, body: TermsBody, request: Request) -> JSONResponse:
        """DL-177: the user opened a newer version of the Terms of Use."""
        return self._view(await self._account.accept_terms(request.state.session.user_id or "", body.version))

    async def password(self, body: PasswordBody, request: Request) -> JSONResponse:
        ended = await self._account.change_password(request.state.session, body.current_password, body.new_password)
        return self._mapper.to_response(ended if not ended.is_success else Result.ok({"other_sessions_ended": ended.value}))

    def _view(self, user: Result[User, Any]) -> JSONResponse:
        if not user.is_success:
            return self._mapper.to_response(user)
        u = user.value
        return self._mapper.to_response(Result.ok({
            "id": u.id, "email": u.email, "display_name": u.display_name, "avatar_url": u.avatar_url,
            "email_verified": u.email_verified_at is not None, "created_at": u.created_at.isoformat(),
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            "terms_accepted": u.system_metadata.get("terms_accepted")}))

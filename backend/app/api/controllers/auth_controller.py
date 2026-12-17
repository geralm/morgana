from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api.contract_router import ContractRouter
from app.api.result_http_mapper import ResultHttpMapper
from app.api.schemas.auth_schemas import LoggedOut, LoginAnswer, SessionRevoked, SessionView
from app.api.session_cookie import SessionCookie
from app.application.auth.password_login import PasswordLogin
from app.application.auth.session_issuer import SessionIssuer
from app.shared.result import Result


class LoginBody(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class AuthController:
    """`/api/auth/*` (api.md): login by email and password (DL-173), logout, list and revoke the user's sessions
    (AD-17)."""

    def __init__(self, login: PasswordLogin, auth: SessionIssuer, cookie: SessionCookie, mapper: ResultHttpMapper
                 ) -> None:
        self._login = login
        self._auth = auth
        self._cookie = cookie
        self._mapper = mapper
        self.router = ContractRouter(prefix="/api/auth", tags=["auth"])
        self.router.add_api_route("/login", self.login, methods=["POST"], response_model=LoginAnswer)
        self.router.add_api_route("/logout", self.logout, methods=["POST"], response_model=LoggedOut)
        self.router.add_api_route("/sessions", self.sessions, methods=["GET"], response_model=list[SessionView])
        self.router.add_api_route("/sessions/{session_id}", self.revoke, methods=["DELETE"], response_model=SessionRevoked)

    async def login(self, body: LoginBody, request: Request) -> JSONResponse:
        user = await self._login.verify(body.email, body.password)
        if not user.is_success:
            return self._mapper.to_response(user)
        issued = await self._auth.issue(user.value.id, request.headers.get("user-agent"))
        if not issued.is_success:
            return self._mapper.to_response(issued)
        response = self._mapper.to_response(Result.ok({"session_id": issued.value.session_id,
                                                       "expires_at": issued.value.expires_at}))
        self._cookie.set(response, request, issued.value)
        return response

    async def logout(self, request: Request) -> JSONResponse:
        revoked = await self._auth.revoke(request.state.session.id, request.state.session.user_id)
        response = self._mapper.to_response(revoked if not revoked.is_success else Result.ok({"logged_out": True}))
        self._cookie.clear(response, request)
        return response

    async def sessions(self, request: Request) -> JSONResponse:
        return self._mapper.to_response(await self._auth.list_sessions(request.state.session))

    async def revoke(self, session_id: str, request: Request) -> JSONResponse:
        revoked = await self._auth.revoke(session_id, request.state.session.user_id)
        return self._mapper.to_response(revoked if not revoked.is_success else Result.ok({"revoked": session_id}))

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.api.result_http_mapper import ResultHttpMapper
from app.api.session_cookie import SessionCookie
from app.application.auth.session_issuer import SessionIssuer


class SessionGuard:
    """Every route and the SSE stream need a session (AD-17), except login, the setup steps that
    run before an owner exists, and health. The session is put on `request.state.session`.
    Paths outside `/api/` are the web app's own files (served by the desktop build, DL-181), which hold no data."""

    OPEN_PATHS = frozenset({"/api/health", "/api/setup/status", "/api/setup/owner", "/api/setup/restore",
                            "/api/setup/currencies", "/api/auth/login"})

    def __init__(self, auth: SessionIssuer, cookie: SessionCookie, mapper: ResultHttpMapper) -> None:
        self._auth = auth
        self._cookie = cookie
        self._mapper = mapper

    async def __call__(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        path = request.url.path
        if not path.startswith("/api/") or path in self.OPEN_PATHS:
            return await call_next(request)
        session = await self._auth.authenticate(self._cookie.read(request))
        if not session.is_success:
            return self._mapper.to_response(session)
        request.state.session = session.value
        return await call_next(request)

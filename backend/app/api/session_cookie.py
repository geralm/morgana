from __future__ import annotations

from fastapi import Request, Response

from app.application.auth.auth_service import AuthService, IssuedSession


class SessionCookie:
    """The session cookie (architecture.md §5): HttpOnly, SameSite=Strict, Secure over HTTPS.

    HTTPS is detected from the scheme the owner's proxy reports (`X-Forwarded-Proto`, AD-18).
    """

    NAME = "fa_session"
    PATH = "/api"

    def read(self, request: Request) -> str | None:
        return request.cookies.get(self.NAME)

    def set(self, response: Response, request: Request, issued: IssuedSession) -> None:
        response.set_cookie(self.NAME, issued.token, max_age=int(AuthService.LIFETIME.total_seconds()),
                            path=self.PATH, httponly=True, samesite="strict", secure=self._is_https(request))

    def clear(self, response: Response, request: Request) -> None:
        response.delete_cookie(self.NAME, path=self.PATH, httponly=True, samesite="strict",
                               secure=self._is_https(request))

    @staticmethod
    def _is_https(request: Request) -> bool:
        forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
        return (forwarded or request.url.scheme) == "https"

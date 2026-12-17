from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.api.result_http_mapper import ResultHttpMapper
from app.application.setup.setup_service import SetupService
from app.shared.result import ErrorDetail, ErrorType, Result


class SetupGate:
    """Before setup, every route except `/api/setup/*` and `/api/health` returns 409 `setup_required`
    (architecture.md §4, api.md §1). Health stays open so Compose can check the container.
    Paths outside `/api/` are the web app's own files (desktop build, DL-181), so setup itself can load."""

    OPEN_PREFIXES = ("/api/setup/", "/api/health")

    def __init__(self, setup: SetupService, mapper: ResultHttpMapper) -> None:
        self._setup = setup
        self._mapper = mapper

    async def __call__(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        path = request.url.path
        if not path.startswith("/api/") or path.startswith(self.OPEN_PREFIXES) or await self._setup.is_complete():
            return await call_next(request)
        return self._mapper.to_response(Result.fail(
            ErrorType.CONFLICT, ErrorDetail("setup_required", "Finish setting up the app first.")))

from __future__ import annotations

from dataclasses import dataclass

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.result_http_mapper import ResultHttpMapper
from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class HealthStatus:
    status: str


class HealthController:
    """`GET /api/health`: liveness only.

    Exempt from the session check and from `setup_required` (DL-5). Returns no
    content and no version. No service behind it yet (DL-17).
    """

    def __init__(self, mapper: ResultHttpMapper) -> None:
        self._mapper = mapper
        self.router = APIRouter(prefix="/api", tags=["health"])
        self.router.add_api_route("/health", self.health, methods=["GET"])

    async def health(self) -> JSONResponse:
        result: Result[HealthStatus, ErrorDetail] = Result.ok(HealthStatus(status="ok"))
        return self._mapper.to_response(result)

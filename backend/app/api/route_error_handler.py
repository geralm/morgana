from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.api.result_http_mapper import ResultHttpMapper
from app.shared.result import ErrorDetail, ErrorType, Result


class RouteErrorHandler:
    """Unknown routes and wrong methods → the api.md §1 error shape instead of FastAPI's `{"detail": ...}`."""

    def __init__(self, mapper: ResultHttpMapper) -> None:
        self._mapper = mapper

    async def __call__(self, request: Request, exc: HTTPException) -> JSONResponse:
        if exc.status_code == 405:
            return self._mapper.to_response(Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "method_not_allowed", "This method is not allowed here.")))
        if exc.status_code == 404:
            return self._mapper.to_response(Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Not found.")))
        return self._mapper.to_response(Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
            "http_error", "The request failed.", {"status": exc.status_code})))

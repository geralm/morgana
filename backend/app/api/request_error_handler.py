from __future__ import annotations

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.result_http_mapper import ResultHttpMapper
from app.shared.result import ErrorDetail, ErrorType, Result


class RequestErrorHandler:
    """Malformed request bodies → the api.md §1 error shape with field names only.

    FastAPI's default echoes the submitted values, which can include a password or an API key.
    """

    def __init__(self, mapper: ResultHttpMapper) -> None:
        self._mapper = mapper

    async def __call__(self, request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(str(part) for part in error.get("loc", ()) if part != "body")
                         for error in exc.errors()})
        return self._mapper.to_response(Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
            "invalid_input", "The request is not valid.", {"fields": fields})))

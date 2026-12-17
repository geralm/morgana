from __future__ import annotations

import dataclasses
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.shared.result import ErrorDetail, ErrorType, Result


class ResultHttpMapper:
    """Turns a `Result[T, ErrorDetail]` into an HTTP response (conventions.md §2).

    Success → 200 with the value as JSON. Failure → the api.md §1 error body
    `{"error": {"code", "message", "details"}}` with the status from the
    conventions.md §2 table. Specific codes override their type's default status.
    """

    _STATUS_BY_TYPE: dict[ErrorType, int] = {
        ErrorType.NOT_FOUND: 404,
        ErrorType.VALIDATION_ERROR: 422,
        ErrorType.UNAUTHORIZED: 401,
        ErrorType.CONFLICT: 409,
        ErrorType.DATABASE_ERROR: 503,
        ErrorType.INTERNAL_ERROR: 500,
    }

    _STATUS_BY_CODE: dict[str, int] = {
        "setup_required": 409,
        "mode_forbidden": 403,
        "capability_unavailable": 424,
        "provider_failure": 502,
        "too_many_attempts": 429,     # DL-40
        "feedback_unavailable": 424,  # DL-175
        "feedback_not_sent": 502,
        "method_not_allowed": 405,
    }

    def to_response(self, result: Result[Any, ErrorDetail], success_status: int = 200) -> JSONResponse:
        if result.is_success:
            return JSONResponse(status_code=success_status, content=self._encode(result.value))
        detail = result.error_details or ErrorDetail(code="unexpected", message="Unexpected error.")
        status = self._STATUS_BY_CODE.get(detail.code, self._STATUS_BY_TYPE.get(result.error, 500))
        body = {"error": {"code": detail.code, "message": detail.message, "details": detail.details}}
        return JSONResponse(status_code=status, content=jsonable_encoder(body))

    def _encode(self, value: Any) -> Any:
        if dataclasses.is_dataclass(value) and not isinstance(value, type):
            return jsonable_encoder(dataclasses.asdict(value))
        return jsonable_encoder(value)

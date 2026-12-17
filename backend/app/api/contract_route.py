from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any, ClassVar

from fastapi.routing import APIRoute
from pydantic import TypeAdapter
from starlette.requests import Request
from starlette.responses import Response

from app.api.schemas.error_schemas import ApiErrorBody


class ContractRoute(APIRoute):
    """A route whose JSON answers are checked against the models it declares (DL-171).

    The declared models are the schema (`openapi.json`) the frontend types are generated from. The check runs
    only when `checks_responses` is on, which the test suite does: a body the model does not describe fails the
    test. The running app never checks, so no response value can reach a log (AD-21).
    """

    checks_responses: ClassVar[bool] = False

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def checked(request: Request) -> Response:
            response = await handler(request)
            if ContractRoute.checks_responses:
                self._check(response)
            return response

        return checked

    def _check(self, response: Response) -> None:
        if "json" not in (response.media_type or response.headers.get("content-type", "")):
            return
        model = self._model_for(response.status_code)
        if model is None:
            raise AssertionError(f"{self.path}: no model declared for status {response.status_code}")
        TypeAdapter(model).validate_json(bytes(response.body), strict=True)

    def _model_for(self, status: int) -> Any:
        if status >= 400:
            return ApiErrorBody
        declared = (self.responses or {}).get(status) or (self.responses or {}).get(str(status))
        if declared and "model" in declared:
            return declared["model"]
        return self.response_model

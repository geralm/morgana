from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.controllers.health_controller import HealthController
from app.api.result_http_mapper import ResultHttpMapper
from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app")


class Container:
    """Composition root: builds adapters, services and controllers once (conventions.md §1).

    Nothing imports this module except the server entry point.
    """

    def __init__(self) -> None:
        self.result_http_mapper = ResultHttpMapper()
        self.health_controller = HealthController(self.result_http_mapper)


def create_app() -> FastAPI:
    container = Container()
    app = FastAPI(title="Finance Assistant", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.container = container
    app.include_router(container.health_controller.router)

    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Programmer errors only (conventions.md §2 rule 2). Log the type, never content (AD-21).
        _logger.error("unexpected_error type=%s path=%s", type(exc).__name__, request.url.path)
        result: Result[None, ErrorDetail] = Result.fail(
            ErrorType.INTERNAL_ERROR, ErrorDetail(code="unexpected", message="Unexpected error.")
        )
        return container.result_http_mapper.to_response(result)

    app.add_exception_handler(Exception, unexpected_error)
    return app

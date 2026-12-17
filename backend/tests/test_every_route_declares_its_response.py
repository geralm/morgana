"""DL-171: every API route declares what it answers, so the generated frontend types cover the whole API. A route
that answers a file or a stream declares no JSON model; every other route does."""
from __future__ import annotations

from fastapi.routing import APIRoute

from app.api.contract_route import ContractRoute
from app.devtools.openapi_writer import OpenApiWriter

FILES_AND_STREAMS = {"/api/exports/{export_id}", "/api/documents/{document_id}/file", "/api/full-export", "/api/events"}


def test_every_route_declares_its_response() -> None:
    api = OpenApiWriter().app().state.container.api
    routes = [r for router in api.routers() for r in router.routes if isinstance(r, APIRoute)]
    assert routes
    for route in routes:
        assert isinstance(route, ContractRoute), route.path
        if route.path in FILES_AND_STREAMS:
            continue
        assert route.response_model is not None, f"{route.methods} {route.path}"
        assert ("4XX" in route.responses) and ("5XX" in route.responses), route.path

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.composition.agent_module import AgentModule
from app.composition.api_module import ApiModule
from app.composition.insights_module import InsightsModule
from app.composition.intake_module import IntakeModule
from app.composition.ledger_module import LedgerModule
from app.composition.platform_module import PlatformModule
from app.config.bootstrap_config import BootstrapConfig
from app.config.json_logging import LoggingSetup
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app")


class Container:
    """Composition root (conventions.md §1): builds each context once, in dependency order, in `app/composition/`.

    Nothing imports this module except the server entry point and the dev CLI. The attributes after the modules
    are the services the server, the dev CLI and the tests reach directly.
    `clock` and `id_generator` can be replaced for repeatable runs (DL-25).
    """

    def __init__(self, config: BootstrapConfig, clock: Clock | None = None,
                 id_generator: IdGenerator | None = None) -> None:
        self.platform = p = PlatformModule(config, clock, id_generator)
        self.ledger = ledger = LedgerModule(p)
        self.intake = intake = IntakeModule(p, ledger)
        self.insights = insights = InsightsModule(p, ledger)
        self.agent = agent = AgentModule(p, ledger, intake, insights)
        self.api = api = ApiModule(p, ledger, intake, insights, agent)

        self.config, self.clock, self.id_generator, self.codec = p.config, p.clock, p.id_generator, p.codec
        self.text_normalizer, self.unit_of_work_factory, self.instance_store = (
            p.text_normalizer, p.unit_of_work_factory, p.instance_store)
        self.secret_key_move, self.secret_key, self.secrets, self.storage = (
            p.secret_key_move, p.secret_key, p.secrets, p.storage)
        self.event_bus, self.event_log = p.event_bus, p.event_log
        self.operations, self.command_serializer, self.review_queries = (
            ledger.operations, ledger.command_serializer, ledger.review_queries)
        self.agent_decider, self.instance_initializer, self.catalog_seeder = (
            ledger.agent_decider, ledger.instance_initializer, ledger.catalog_seeder)
        self.document_parser, self.ingestion, self.conversation, self.messages = (
            intake.document_parser, intake.ingestion, intake.conversation, intake.messages)
        self.unprocessed_queries = intake.unprocessed_queries
        self.query_engine, self.excel_exporter = insights.query_engine, insights.excel_exporter
        self.tool_binder, self.assistant, self.chat_turns = agent.tool_binder, agent.assistant, agent.chat_turns
        self.retry_worker, self.plan_executor = agent.retry_worker, agent.plan_executor
        self.setup, self.dashboard_writes = api.setup, api.dashboard_writes
        self.account_purge, self.backup_restore = api.account_purge, api.backup_restore

    def start(self) -> Result[None, ErrorDetail]:
        return self.platform.start()


def create_app() -> FastAPI:
    config = BootstrapConfig.from_env(os.environ)
    if not config.is_success:
        raise RuntimeError(f"Invalid configuration: {config.error_details.message}")  # refuse to start
    os.umask(0o077)   # every file the app creates is readable by `app` only (finance.db, traces)
    LoggingSetup().configure(config.value.log_level)   # JSON lines, no content (AD-21)
    container = Container(config.value)
    started = container.start()
    if not started.is_success:
        _logger.error("startup_refused", extra={"fields": {"code": started.error_details.code}})
        raise RuntimeError(started.error_details.message)  # refuse to start (AD-13, DL-34)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await container.event_log.start()   # before any request can publish (api.md §3 replay)
        if container.instance_store.is_open():
            moved = await container.api.owner_to_user_move.run()   # DL-173, before setup status is first read
            if not moved.is_success:
                _logger.error("startup_refused", extra={"fields": {"code": moved.error_details.code}})
                raise RuntimeError(moved.error_details.message)
        if await container.setup.is_complete():
            seeded = await container.catalog_seeder.ensure_seeded()   # instances set up before Epic 6 (DL-74)
            if not seeded.is_success:
                _logger.error("startup_refused", extra={"fields": {"code": seeded.error_details.code}})
                raise RuntimeError(seeded.error_details.message)
        if container.config.models_dir is not None:
            # Fail at startup, not on the first document (AD-7): missing package or model refuses to start.
            reader = await container.document_parser.start()
            if not reader.is_success:
                _logger.error("startup_refused", extra={"fields": {"code": reader.error_details.code}})
                raise RuntimeError(reader.error_details.message)
        container.retry_worker.start()
        yield
        await container.retry_worker.stop()
        await container.chat_turns.wait_idle()
        await container.event_log.stop()

    app = FastAPI(title="Morgana", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    _logger.info("instance_ready", extra={"fields": {"store_open": container.instance_store.is_open()}})
    app.state.container = container
    for router in container.api.routers():
        app.include_router(router)
    if container.config.web_dir is not None:
        # The desktop build serves the web app itself (DL-181); mounted after the routes, so /api/* wins.
        app.mount("/", StaticFiles(directory=container.config.web_dir, html=True), name="web")
    # Starlette runs the last-added middleware first: the setup gate, then the session guard.
    app.middleware("http")(container.api.session_guard)
    app.middleware("http")(container.api.setup_gate)
    app.add_exception_handler(RequestValidationError, container.api.request_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, container.api.route_error_handler)  # type: ignore[arg-type]

    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Programmer errors only (conventions.md §2 rule 2). Log the type, never content (AD-21).
        _logger.error("unexpected_error", extra={"fields": {"type": type(exc).__name__, "path": request.url.path}})
        result: Result[None, ErrorDetail] = Result.fail(
            ErrorType.INTERNAL_ERROR, ErrorDetail(code="unexpected", message="Unexpected error.")
        )
        return container.api.result_http_mapper.to_response(result)

    app.add_exception_handler(Exception, unexpected_error)
    return app

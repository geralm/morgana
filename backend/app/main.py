from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.adapters.events.in_process.in_process_event_bus import InProcessEventBus
from app.adapters.persistence.csv.csv_table_store import CsvTableStore
from app.adapters.persistence.csv.csv_worker_guard import CsvWorkerGuard
from app.adapters.persistence.row_codec import RowCodec
from app.adapters.persistence.sqlite.sqlite_table_store import SqliteTableStore
from app.adapters.persistence.table_unit_of_work import TableStore, TableUnitOfWorkFactory
from app.adapters.storage.local.local_storage_provider import LocalStorageProvider
from app.api.controllers.health_controller import HealthController
from app.api.result_http_mapper import ResultHttpMapper
from app.config.bootstrap_config import BootstrapConfig
from app.domain.models.enums import PersistenceKind
from app.shared.clock import Clock, SystemClock
from app.shared.dataclass_codec import DataclassCodec
from app.shared.id_generator import IdGenerator, UuidIdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer

_logger = logging.getLogger("app")


class Container:
    """Composition root: builds adapters, services and controllers once (conventions.md §1).

    Nothing imports this module except the server entry point and the dev CLI.
    `clock` and `id_generator` can be replaced for repeatable runs (DL-25).
    """

    def __init__(
        self,
        config: BootstrapConfig,
        clock: Clock | None = None,
        id_generator: IdGenerator | None = None,
    ) -> None:
        self.config = config
        self.clock: Clock = clock or SystemClock()
        self.id_generator: IdGenerator = id_generator or UuidIdGenerator()
        self.text_normalizer = TextNormalizer()
        self.codec = DataclassCodec()

        self.csv_worker_guard: CsvWorkerGuard | None = None
        store: TableStore
        if config.persistence is PersistenceKind.CSV:
            csv_dir = config.data_dir / "csv"
            self.csv_worker_guard = CsvWorkerGuard(csv_dir)
            store = CsvTableStore(csv_dir, RowCodec())
        else:
            config.data_dir.mkdir(parents=True, exist_ok=True)
            store = SqliteTableStore(config.data_dir / "finance.db", RowCodec())
        self.unit_of_work_factory = TableUnitOfWorkFactory(lambda: store, self.codec)
        self.storage = LocalStorageProvider(config.files_dir)
        self.event_bus = InProcessEventBus()

        self.result_http_mapper = ResultHttpMapper()
        self.health_controller = HealthController(self.result_http_mapper)

    def start(self) -> Result[None, ErrorDetail]:
        """Checks that must pass before serving: CSV mode allows one worker only (AD-13)."""
        if self.csv_worker_guard is not None:
            return self.csv_worker_guard.acquire()
        return Result.ok(None)


def create_app() -> FastAPI:
    config = BootstrapConfig.from_env(os.environ)
    if not config.is_success:
        raise RuntimeError(f"Invalid configuration: {config.error_details.message}")  # refuse to start
    logging.basicConfig(level=config.value.log_level)
    container = Container(config.value)
    started = container.start()
    if not started.is_success:
        _logger.error("startup_refused code=%s", started.error_details.code)
        raise RuntimeError(started.error_details.message)  # refuse to start (AD-13)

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

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.adapters.events.in_process.in_process_event_bus import InProcessEventBus
from app.adapters.persistence.csv.csv_table_store import CsvTableStore
from app.adapters.persistence.row_codec import RowCodec
from app.adapters.persistence.single_process_guard import SingleProcessGuard
from app.adapters.persistence.sqlite.sqlite_table_store import SqliteTableStore
from app.adapters.persistence.table_unit_of_work import TableStore, TableUnitOfWorkFactory
from app.adapters.storage.local.local_storage_provider import LocalStorageProvider
from app.api.controllers.health_controller import HealthController
from app.application.operations.commands.catalog import (
    CreateAccountCommand,
    CreateCategoryCommand,
    InitializeInstanceCommand,
    UpdateSettingsCommand,
)
from app.application.operations.commands.catalog_handlers import (
    CreateAccountHandler,
    CreateCategoryHandler,
    InitializeInstanceHandler,
    UpdateSettingsHandler,
)
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.link_handlers import LinkHandler, UnlinkHandler
from app.application.operations.commands.movement_handlers import (
    EditFieldsHandler,
    RegisterMovementsHandler,
    RestoreHandler,
    SetTypeHandler,
    SoftDeleteHandler,
)
from app.application.operations.commands.movements import (
    EditFieldsCommand,
    LinkCommand,
    RegisterMovementsCommand,
    RestoreCommand,
    SetTypeCommand,
    SoftDeleteCommand,
    UnlinkCommand,
)
from app.application.operations.commands.undo import RevertRecordCommand, UndoGroupCommand
from app.application.operations.commands.undo_handlers import RevertRecordHandler, UndoGroupHandler
from app.application.operations.instance_initializer import InstanceInitializer
from app.application.operations.mode_authorizer import ModeAuthorizer
from app.application.operations.undo_planner import UndoPlanner
from app.application.operations.operations_service import OperationsService
from app.application.review.review_item_factory import ReviewItemFactory
from app.api.result_http_mapper import ResultHttpMapper
from app.config.bootstrap_config import BootstrapConfig
from app.domain.models.enums import PersistenceKind
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.movement_validator import MovementValidator
from app.shared.clock import Clock, SystemClock
from app.shared.currency_catalog import CurrencyCatalog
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

        self.single_process_guard = SingleProcessGuard(config.data_dir)
        store: TableStore
        if config.persistence is PersistenceKind.CSV:
            store = CsvTableStore(config.data_dir / "csv", RowCodec())
        else:
            store = SqliteTableStore(config.data_dir / "finance.db", RowCodec())
        self.unit_of_work_factory = TableUnitOfWorkFactory(lambda: store, self.codec)
        self.storage = LocalStorageProvider(config.files_dir)
        self.event_bus = InProcessEventBus()

        handlers: dict[type, object] = {
            RegisterMovementsCommand: RegisterMovementsHandler(),
            EditFieldsCommand: EditFieldsHandler(),
            SetTypeCommand: SetTypeHandler(),
            SoftDeleteCommand: SoftDeleteHandler(),
            RestoreCommand: RestoreHandler(),
            LinkCommand: LinkHandler(),
            UnlinkCommand: UnlinkHandler(),
            CreateAccountCommand: CreateAccountHandler(self.text_normalizer),
            CreateCategoryCommand: CreateCategoryHandler(self.text_normalizer),
            UpdateSettingsCommand: UpdateSettingsHandler(CurrencyCatalog()),
            InitializeInstanceCommand: InitializeInstanceHandler(config.persistence),
            UndoGroupCommand: UndoGroupHandler(UndoPlanner(self.codec)),
            RevertRecordCommand: RevertRecordHandler(UndoPlanner(self.codec)),
        }
        self.command_serializer = CommandSerializer(self.codec)
        self.command_serializer.register(UndoGroupCommand)
        self.command_serializer.register(RevertRecordCommand)
        self.operations = OperationsService(
            self.unit_of_work_factory, handlers, ModeAuthorizer(), ReviewItemFactory(self.clock, self.id_generator),
            self.command_serializer, self.event_bus, MovementValidator(), CardNumberMasker(), self.codec,
            self.clock, self.id_generator,
        )
        self.instance_initializer = InstanceInitializer(self.operations)

        self.result_http_mapper = ResultHttpMapper()
        self.health_controller = HealthController(self.result_http_mapper)

    def start(self) -> Result[None, ErrorDetail]:
        """Checks that must pass before serving: one worker only, in every mode (AD-13, DL-34)."""
        return self.single_process_guard.acquire()


def create_app() -> FastAPI:
    config = BootstrapConfig.from_env(os.environ)
    if not config.is_success:
        raise RuntimeError(f"Invalid configuration: {config.error_details.message}")  # refuse to start
    logging.basicConfig(level=config.value.log_level)
    container = Container(config.value)
    started = container.start()
    if not started.is_success:
        _logger.error("startup_refused code=%s", started.error_details.code)
        raise RuntimeError(started.error_details.message)  # refuse to start (AD-13, DL-34)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        seeded = await container.instance_initializer.ensure_initialized()
        if not seeded.is_success:
            _logger.error("startup_refused code=%s", seeded.error_details.code)
            raise RuntimeError(seeded.error_details.message)  # refuse to start without a usable store
        _logger.info("instance_ready seeded=%s persistence=%s", seeded.value, container.config.persistence.value)
        yield

    app = FastAPI(title="Finance Assistant", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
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

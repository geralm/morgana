from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.adapters.events.in_process.in_process_event_bus import InProcessEventBus
from app.adapters.export.openpyxl_writer import OpenpyxlWriter
from app.adapters.llm.agent_llm_resolver import AgentLLMResolver
from app.adapters.llm.chat_model_factory import ChatModelFactory
from app.adapters.llm.debug_tracer import DebugTracer
from app.adapters.llm.langchain_embedder import LangChainEmbedder
from app.adapters.llm.langchain_environment import LangChainEnvironment
from app.adapters.llm.provider_model_catalog import ProviderModelCatalog
from app.adapters.llm.transcriber_resolver import TranscriberResolver
from app.adapters.llm.usage_recorder import UsageRecorder
from app.adapters.llm.vision_llm_resolver import VisionLLMResolver
from app.adapters.parser.docingest.docingest_parser import DocingestParser
from app.adapters.persistence.instance_eraser import InstanceEraser
from app.adapters.persistence.instance_store import InstanceStore
from app.adapters.persistence.row_codec import RowCodec
from app.adapters.persistence.single_process_guard import SingleProcessGuard
from app.adapters.persistence.sqlite.sqlite_database import SqliteDatabase
from app.adapters.persistence.sqlite.sqlite_unit_of_work import SqliteUnitOfWorkFactory
from app.adapters.sandbox.subprocess.subprocess_sandbox import SubprocessSandbox
from app.adapters.secrets.file_secret_store import FileSecretStore
from app.adapters.secrets.secret_key_file import SecretKeyFile
from app.adapters.secrets.secret_key_move import SecretKeyMove
from app.adapters.security.argon2_password_hasher import Argon2PasswordHasher
from app.adapters.storage.encrypting.encrypting_storage_provider import EncryptingStorageProvider
from app.adapters.storage.local.local_storage_provider import LocalStorageProvider
from app.agents.assistant.assistant_graph import AssistantGraph
from app.agents.assistant.chat_turn_runner import ChatTurnRunner
from app.agents.assistant.conversation_memory import ConversationMemory
from app.agents.assistant.file_plan import FilePlan
from app.agents.assistant.prompt_builder import PromptBuilder
from app.agents.binding import ToolBinder
from app.agents.ingestion.ingestion_graph import IngestionGraph
from app.agents.tools.analysis_tools import AnalysisTools
from app.agents.tools.plan_tools import PlanTools
from app.agents.tools.propose_tools import ProposeTools
from app.agents.tools.python_tools import PythonTools
from app.agents.tools.read_tools import ReadTools
from app.agents.tools.review_tools import ReviewTools
from app.agents.tools.tool_result import ToolResult
from app.agents.tools.write_command_factory import WriteCommandFactory
from app.agents.tools.write_tools import WriteTools
from app.api.backup_uploads import BackupUploads
from app.api.controllers.accounts_controller import AccountsController
from app.api.controllers.agent_decisions_controller import AgentDecisionsController
from app.api.controllers.analysis_controller import AnalysisController
from app.api.controllers.auth_controller import AuthController
from app.api.controllers.backup_controller import BackupController
from app.api.controllers.catalog_controller import CatalogController
from app.api.controllers.documents_controller import DocumentsController
from app.api.controllers.events_controller import EventsController
from app.api.controllers.health_controller import HealthController
from app.api.controllers.history_controller import HistoryController
from app.api.controllers.messages_controller import MessagesController
from app.api.controllers.movements_controller import MovementsController
from app.api.controllers.plan_controller import PlanController
from app.api.controllers.purge_controller import PurgeController
from app.api.controllers.records_controller import RecordsController
from app.api.controllers.review_controller import ReviewController
from app.api.controllers.settings_controller import SettingsController
from app.api.controllers.setup_controller import SetupController
from app.api.controllers.undo_controller import UndoController
from app.api.controllers.unprocessed_controller import UnprocessedController
from app.api.request_error_handler import RequestErrorHandler
from app.api.result_http_mapper import ResultHttpMapper
from app.api.route_error_handler import RouteErrorHandler
from app.api.session_cookie import SessionCookie
from app.api.session_guard import SessionGuard
from app.api.setup_gate import SetupGate
from app.api.write_response import WriteResponse
from app.application.auth.auth_service import AuthService
from app.application.auth.login_rate_limiter import LoginRateLimiter
from app.application.automatic.agent_decider import AgentDecider
from app.application.catalog.catalog_queries import CatalogQueries
from app.application.catalog.catalog_seeder import CatalogSeeder
from app.application.catalog.catalog_service import CatalogService
from app.application.classification.catalog_view import CatalogView
from app.application.classification.category_suggester import CategorySuggester
from app.application.classification.classification_follow_ups import ClassificationFollowUps
from app.application.classification.hint_book import HintBook
from app.application.classification.hint_recorder import HintRecorder
from app.application.classification.hint_service import HintService
from app.application.classification.similar_items import SimilarItems
from app.application.conversation.conversation_store import ConversationStore
from app.application.conversation.message_service import MessageService
from app.application.dashboard.dashboard_writes import DashboardWrites
from app.application.events.event_log import EventLog
from app.application.export.backup_reader import BackupReader
from app.application.export.full_export import FullExport
from app.application.ingestion.document_files import DocumentFiles
from app.application.ingestion.extraction_checker import ExtractionChecker
from app.application.ingestion.voice_intake import VoiceIntake
from app.application.matching.registration_matcher import RegistrationMatcher
from app.application.operations.account_purge import AccountPurge
from app.application.operations.backup_restore import BackupRestore
from app.application.operations.command_dispatcher import CommandDispatcher
from app.application.operations.commands.catalog import (
    CreateAccountCommand,
    CreateCategoryCommand,
    InitializeInstanceCommand,
    RenameCategoryCommand,
    SeedCatalogCommand,
    SetCategoryActiveCommand,
    UpdateAccountCommand,
    UpdateSettingsCommand,
)
from app.application.operations.commands.catalog_handlers import (
    CreateAccountHandler,
    CreateCategoryHandler,
    InitializeInstanceHandler,
    RenameCategoryHandler,
    SeedCatalogHandler,
    SetCategoryActiveHandler,
    UpdateAccountHandler,
    UpdateSettingsHandler,
)
from app.application.operations.commands.classification import (
    ClassifyCommand,
    CreateEquivalenceGroupCommand,
    DeleteEquivalenceGroupCommand,
    DeleteHintCommand,
    StoreHintEmbeddingsCommand,
    UpdateEquivalenceGroupCommand,
    UpdateHintCommand,
)
from app.application.operations.commands.classification_handlers import (
    ClassifyHandler,
    CreateEquivalenceGroupHandler,
    DeleteEquivalenceGroupHandler,
    DeleteHintHandler,
    StoreHintEmbeddingsHandler,
    UpdateEquivalenceGroupHandler,
    UpdateHintHandler,
)
from app.application.operations.commands.command_serializer import CommandSerializer
from app.application.operations.commands.intake import (
    DiscardDocumentFileCommand,
    DismissUnprocessedCommand,
    EndUnprocessedRetriesCommand,
    MarkUnprocessedRetriedCommand,
    RecordDocumentCommand,
    RecordDocumentResultCommand,
    RecordFileCommand,
    RecordUnprocessedCommand,
    ResolveUnprocessedCommand,
    SubmitPlanCommand,
)
from app.application.operations.commands.intake_handlers import (
    CloseUnprocessedHandler,
    DiscardDocumentFileHandler,
    EndUnprocessedRetriesHandler,
    MarkUnprocessedRetriedHandler,
    RecordDocumentHandler,
    RecordDocumentResultHandler,
    RecordFileHandler,
    RecordUnprocessedHandler,
    SubmitPlanHandler,
)
from app.application.operations.commands.link_handlers import LinkHandler, UnlinkHandler
from app.application.operations.commands.movement_handlers import (
    AttachEvidenceHandler,
    EditFieldsHandler,
    RegisterMovementsHandler,
    RestoreHandler,
    SetTypeHandler,
    SoftDeleteHandler,
)
from app.application.operations.commands.movements import (
    AttachEvidenceCommand,
    EditFieldsCommand,
    LinkCommand,
    RegisterMovementsCommand,
    RestoreCommand,
    SetTypeCommand,
    SoftDeleteCommand,
    UnlinkCommand,
)
from app.application.operations.commands.plan_handlers import InvalidatePlanStepHandler, RecordPlanOutcomeHandler
from app.application.operations.commands.plans import InvalidatePlanStepCommand, RecordPlanOutcomeCommand
from app.application.operations.commands.review import (
    DecideReviewCommand,
    DismissReviewCommand,
    RecordReviewReminderCommand,
    ResolveBatchCommand,
    ResolveReviewCommand,
    ReviseDecisionCommand,
)
from app.application.operations.commands.review_handlers import (
    DecideReviewHandler,
    DismissReviewHandler,
    RecordReviewReminderHandler,
    ResolveBatchHandler,
    ResolveReviewHandler,
    ReviseDecisionHandler,
)
from app.application.operations.commands.undo import RevertRecordCommand, UndoGroupCommand
from app.application.operations.commands.undo_handlers import RevertRecordHandler, UndoGroupHandler
from app.application.operations.instance_initializer import InstanceInitializer
from app.application.operations.mode_authorizer import ModeAuthorizer
from app.application.operations.operation_executor import OperationExecutor
from app.application.operations.operations_service import OperationsService
from app.application.operations.registration_workflow import RegistrationWorkflow
from app.application.operations.stored_command_masker import StoredCommandMasker
from app.application.operations.undo_planner import UndoPlanner
from app.application.plans.plan_card_builder import PlanCardBuilder
from app.application.plans.plan_decisions import PlanDecisions
from app.application.plans.plan_executor import PlanExecutor
from app.application.plans.plan_targets import PlanTargets
from app.application.query.candidate_finder import CandidateFinder
from app.application.query.chart_series import ChartSeries
from app.application.query.excel_exporter import ExcelExporter
from app.application.query.history_queries import HistoryQueries
from app.application.query.movement_browser import MovementBrowser
from app.application.query.movement_queries import MovementQueries
from app.application.query.query_engine import QueryEngine
from app.application.reports.completion_report import CompletionReport
from app.application.review.card_builder import CardBuilder
from app.application.review.card_invalidator import CardInvalidator
from app.application.review.review_decisions import ReviewDecisions
from app.application.review.review_item_factory import ReviewItemFactory
from app.application.review.review_queries import ReviewQueries
from app.application.review.review_reminder import ReviewReminder
from app.application.review.review_subjects import ReviewSubjects
from app.application.settings.capabilities_service import CapabilitiesService
from app.application.settings.ocr_language_source import OcrLanguageSource
from app.application.settings.settings_service import SettingsService
from app.application.settings.usage_report import UsageReport
from app.application.setup.setup_service import SetupService
from app.application.unprocessed.provider_retry_worker import ProviderRetryWorker
from app.application.unprocessed.unanswered_messages import UnansweredMessages
from app.application.unprocessed.unprocessed_queries import UnprocessedQueries
from app.application.unprocessed.unprocessed_retry import UnprocessedRetry
from app.config.bootstrap_config import BootstrapConfig
from app.config.json_logging import LoggingSetup
from app.domain.models.enums import UnprocessedStatus
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.currency_detector import CurrencyDetector
from app.domain.rules.field_merger import FieldMerger
from app.domain.rules.import_allowlist import ImportAllowlist
from app.domain.rules.movement_matcher import MatchWindow
from app.domain.rules.movement_validator import MovementValidator
from app.domain.rules.number_text import NumberText
from app.domain.rules.printed_date_reader import PrintedDateReader
from app.domain.rules.standard_catalog import StandardCatalog
from app.domain.rules.vector_similarity import VectorSimilarity
from app.ports.sandbox import ISandbox
from app.shared.clock import Clock, SystemClock
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.dataclass_codec import DataclassCodec
from app.shared.id_generator import IdGenerator, UuidIdGenerator
from app.shared.money_parser import MoneyParser
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer
from app.shared.timezone_catalog import TimezoneCatalog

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
        # No store until setup creates finance.db (DL-37, DL-158).
        self.unit_of_work_factory = SqliteUnitOfWorkFactory(self.codec)
        self.instance_store = InstanceStore(config.data_dir / "finance.db", self.unit_of_work_factory,
                                            self._database)
        self.secret_key_move = SecretKeyMove(config.data_dir / "secret.key", config.keys_dir / "secret.key")
        self.secret_key = SecretKeyFile(config.keys_dir / "secret.key")
        self.secrets = FileSecretStore(config.data_dir / "secrets.enc", self.secret_key)
        self.password_hasher = Argon2PasswordHasher()
        # NFR-6, DL-14: documents and audio are encrypted at rest with the instance key.
        self.storage = EncryptingStorageProvider(LocalStorageProvider(config.files_dir), self.secret_key)
        self.event_bus = InProcessEventBus()
        LangChainEnvironment().lock_down()   # no LangSmith tracing, ever (AD-21)
        self.usage_recorder = UsageRecorder(self.unit_of_work_factory, self.clock, self.id_generator)
        self.debug_tracer = DebugTracer(config.data_dir / "traces", self.clock, self.id_generator)
        self.chat_models = ChatModelFactory(self.unit_of_work_factory, self.secrets, self.usage_recorder,
                                            self.debug_tracer)
        self.agent_llm = AgentLLMResolver(self.chat_models)
        self.vision_llm = VisionLLMResolver(self.chat_models)   # photos (AD-20, A24)
        self.transcriber = TranscriberResolver(self.chat_models, self.usage_recorder)   # voice notes (FR-CAP-2)

        self.command_serializer = CommandSerializer(self.codec)
        for command_type in (UndoGroupCommand, RevertRecordCommand, RecordDocumentCommand, SubmitPlanCommand,
                             ResolveReviewCommand, DismissReviewCommand, ResolveBatchCommand):
            self.command_serializer.register(command_type)
        self.dispatcher = CommandDispatcher()
        resolve_review = ResolveReviewHandler(self.dispatcher, self.command_serializer)
        classification_cards = ClassificationFollowUps(self.text_normalizer)
        self.review_queries = ReviewQueries(self.unit_of_work_factory, CardBuilder(), CurrencyCatalog(), PlanCardBuilder())
        for command_type, handler in (
            (RegisterMovementsCommand, RegisterMovementsHandler(LinkHandler(), classification_cards)),
            (AttachEvidenceCommand, AttachEvidenceHandler(FieldMerger(), classification_cards)),
            (EditFieldsCommand, EditFieldsHandler(self.text_normalizer, HintRecorder())),
            (SetTypeCommand, SetTypeHandler()),
            (SoftDeleteCommand, SoftDeleteHandler()),
            (RestoreCommand, RestoreHandler()),
            (LinkCommand, LinkHandler()),
            (UnlinkCommand, UnlinkHandler()),
            (CreateAccountCommand, CreateAccountHandler(self.text_normalizer)),
            (UpdateAccountCommand, UpdateAccountHandler(self.text_normalizer)),
            (CreateCategoryCommand, CreateCategoryHandler(self.text_normalizer)),
            (UpdateSettingsCommand, UpdateSettingsHandler(CurrencyCatalog(), TimezoneCatalog())),
            (InitializeInstanceCommand, InitializeInstanceHandler()),
            (SeedCatalogCommand, SeedCatalogHandler(StandardCatalog())),
            (RenameCategoryCommand, RenameCategoryHandler(self.text_normalizer)),
            (SetCategoryActiveCommand, SetCategoryActiveHandler()),
            (ClassifyCommand, ClassifyHandler(self.text_normalizer, HintRecorder())),
            (UpdateHintCommand, UpdateHintHandler(self.text_normalizer, HintRecorder())),
            (DeleteHintCommand, DeleteHintHandler()),
            (CreateEquivalenceGroupCommand, CreateEquivalenceGroupHandler(self.text_normalizer)),
            (DeleteEquivalenceGroupCommand, DeleteEquivalenceGroupHandler()),
            (UpdateEquivalenceGroupCommand, UpdateEquivalenceGroupHandler(self.text_normalizer)),
            (StoreHintEmbeddingsCommand, StoreHintEmbeddingsHandler()),
            (UndoGroupCommand, UndoGroupHandler(UndoPlanner(self.codec))),
            (RevertRecordCommand, RevertRecordHandler(UndoPlanner(self.codec))),
            (RecordDocumentCommand, RecordDocumentHandler(self.text_normalizer)),
            (InvalidatePlanStepCommand, InvalidatePlanStepHandler(ReviewItemFactory(self.clock, self.id_generator))),
            (RecordPlanOutcomeCommand, RecordPlanOutcomeHandler()),
            (SubmitPlanCommand, SubmitPlanHandler(self.command_serializer, StoredCommandMasker(CardNumberMasker()),
                                                  PlanTargets(ReviewSubjects()))),
            (RecordFileCommand, RecordFileHandler()),
            (RecordDocumentResultCommand, RecordDocumentResultHandler()),
            (RecordUnprocessedCommand, RecordUnprocessedHandler()),
            (DismissUnprocessedCommand, CloseUnprocessedHandler(UnprocessedStatus.DISMISSED)),
            (ResolveUnprocessedCommand, CloseUnprocessedHandler(UnprocessedStatus.RESOLVED_MANUALLY)),
            (MarkUnprocessedRetriedCommand, MarkUnprocessedRetriedHandler()),
            (EndUnprocessedRetriesCommand, EndUnprocessedRetriesHandler()),
            (DiscardDocumentFileCommand, DiscardDocumentFileHandler()),
            (ResolveReviewCommand, resolve_review),
            (DismissReviewCommand, DismissReviewHandler()),
            (DecideReviewCommand, DecideReviewHandler(resolve_review)),
            (ReviseDecisionCommand, ReviseDecisionHandler(resolve_review, self.dispatcher)),
            (ResolveBatchCommand, ResolveBatchHandler(resolve_review)),
            (RecordReviewReminderCommand, RecordReviewReminderHandler()),
        ):
            self.dispatcher.register(command_type, handler)
        review_item_factory = ReviewItemFactory(self.clock, self.id_generator)
        authorizer, card_masker = ModeAuthorizer(), CardNumberMasker()
        executor = OperationExecutor(
            self.unit_of_work_factory, self.dispatcher, authorizer, review_item_factory,
            self.command_serializer, self.event_bus, MovementValidator(), card_masker, self.codec,
            self.clock, self.id_generator, self.review_queries, CardInvalidator(self.clock))
        self.agent_decider = AgentDecider(self.agent_llm, (Path(__file__).resolve().parent / "agents" / "prompts"
                                                           / "decide.md").read_text(encoding="utf-8"))
        registration = RegistrationWorkflow(
            self.unit_of_work_factory, executor, authorizer,
            RegistrationMatcher(self.text_normalizer, MatchWindow(), CurrencyCatalog()), self.agent_decider,
            review_item_factory, self.command_serializer, card_masker, self.review_queries, self.clock)
        self.operations = OperationsService(executor, registration)
        self.instance_initializer = InstanceInitializer(self.operations)
        self.catalog_seeder = CatalogSeeder(self.operations)
        self.hint_book = HintBook(self.unit_of_work_factory)

        self.setup = SetupService(self.instance_store, self.unit_of_work_factory, self.instance_initializer,
                                  self.catalog_seeder,
                                  self.operations, self.password_hasher, CurrencyCatalog(), TimezoneCatalog(),
                                  self.clock, self.id_generator)

        self.result_http_mapper = ResultHttpMapper()
        self.health_controller = HealthController(self.result_http_mapper)
        self.auth = AuthService(self.unit_of_work_factory, self.password_hasher, LoginRateLimiter(self.clock),
                                self.clock, self.id_generator)
        self.capabilities = CapabilitiesService(self.unit_of_work_factory, self.operations, self.secrets,
                                                ProviderModelCatalog(self.chat_models.gate))
        # The document reader (AD-7, DL-54): off when APP_MODELS_DIR is unset (tests, dev CLI).
        self.document_parser = DocingestParser(
            config.models_dir, OcrLanguageSource(self.unit_of_work_factory, self.instance_store))
        self.session_cookie = SessionCookie()
        self.setup_controller = SetupController(self.setup, self.auth, self.capabilities, self.session_cookie,
                                                self.result_http_mapper)
        self.auth_controller = AuthController(self.auth, self.session_cookie, self.result_http_mapper)
        self.event_log = EventLog(self.event_bus)
        currencies = CurrencyCatalog()
        self.embedder = LangChainEmbedder(self.chat_models, self.usage_recorder)
        self.category_suggester = CategorySuggester(
            self.unit_of_work_factory, self.hint_book,
            SimilarItems(self.hint_book, self.embedder, self.operations, VectorSimilarity()),
            self.agent_llm, self.text_normalizer,
            (Path(__file__).resolve().parent / "agents" / "prompts" / "classification.md").read_text(encoding="utf-8"))
        self.ingestion = IngestionGraph(
            self.unit_of_work_factory, self.operations, self.storage, self.document_parser, self.agent_llm,
            self.vision_llm, ExtractionChecker(CardNumberMasker(), NumberText(), PrintedDateReader(),
                                               CurrencyDetector(currencies.codes())),
            CardNumberMasker(), currencies, self.event_bus, self.clock, self.category_suggester)
        self.events_controller = EventsController(self.event_log, self.auth, self.session_cookie)
        self.settings = SettingsService(self.unit_of_work_factory, self.operations, self.capabilities, self.clock)
        self.catalog_controller = CatalogController(CatalogService(self.unit_of_work_factory, self.operations),
                                                    HintService(self.unit_of_work_factory, self.operations),
                                                    self.result_http_mapper)
        self.settings_controller = SettingsController(self.settings, UsageReport(self.unit_of_work_factory),
                                                      self.clock, self.result_http_mapper)
        self.money = MoneyParser(CurrencyCatalog())
        self.conversation = ConversationStore(self.unit_of_work_factory, CardNumberMasker(), self.clock)
        self.messages = MessageService(self.unit_of_work_factory, self.operations, self.conversation, self.clock,
                                       self.id_generator)
        self.excel_exporter = ExcelExporter(self.unit_of_work_factory, self.text_normalizer, OpenpyxlWriter(),
                                            self.storage, CurrencyCatalog(), self.id_generator, self.clock)
        self.query_engine = QueryEngine(self.unit_of_work_factory, self.text_normalizer)   # chat and API (FR-ANA-9)
        self.sandbox: ISandbox = SubprocessSandbox(ImportAllowlist())   # AD-14: generated Python only here (rule 12)
        self.analysis_controller = AnalysisController(self.query_engine, self.excel_exporter, self.messages,
                                                      self.result_http_mapper)
        tool_results = ToolResult()
        self.movement_queries = MovementQueries(self.unit_of_work_factory)
        self.write_commands = WriteCommandFactory(self.money, self.text_normalizer, self.movement_queries)
        self.tool_binder = ToolBinder(
            ReadTools(self.movement_queries,
                      CandidateFinder(self.unit_of_work_factory, self.text_normalizer), self.money, tool_results,
                      CatalogView(self.unit_of_work_factory)),
            WriteTools(self.operations, self.write_commands, tool_results),
            ProposeTools(self.operations, tool_results),
            PlanTools(self.operations, self.write_commands, self.command_serializer, tool_results),
            ReviewTools(self.review_queries, self.operations, tool_results),
            AnalysisTools(self.query_engine, self.excel_exporter, ChartSeries(), self.money, tool_results),
            PythonTools(self.query_engine, self.sandbox, tool_results))
        self.assistant = AssistantGraph(self.agent_llm, self.tool_binder, PromptBuilder())
        self.chat_turns = ChatTurnRunner(self.assistant, self.messages, self.conversation, ConversationMemory(),
                                         self.event_bus, self.review_queries, self.ingestion,
                                         VoiceIntake(self.unit_of_work_factory, self.operations, self.storage,
                                                     self.transcriber, CardNumberMasker(), self.event_bus, self.clock),
                                         UnprocessedQueries(self.unit_of_work_factory),
                                         CompletionReport(self.unit_of_work_factory, self.review_queries),
                                         FilePlan(self.operations, self.command_serializer, self.money),
                                         UnansweredMessages(self.unit_of_work_factory, self.operations))
        document_files = DocumentFiles(self.unit_of_work_factory, self.storage)
        self.retry_worker = ProviderRetryWorker(   # DL-139: inputs the provider did not answer, retried
            self.unit_of_work_factory, self.operations, document_files, self.conversation, self.event_bus, self.clock,
            self.id_generator, self.chat_turns.retry_quietly, self.instance_store.is_open)
        self.documents_controller = DocumentsController(document_files, self.result_http_mapper)
        self.messages_controller = MessagesController(self.messages, self.chat_turns, self.review_queries,
                                                      document_files, self.result_http_mapper)
        self.unprocessed_queries = UnprocessedQueries(self.unit_of_work_factory)
        self.undo_controller = UndoController(self.operations, self.result_http_mapper)
        self.history_queries = HistoryQueries(self.unit_of_work_factory)
        self.dashboard_writes = DashboardWrites(self.operations, self.unit_of_work_factory, self.money)
        write_response = WriteResponse(self.review_queries, self.result_http_mapper)
        self.movements_controller = MovementsController(MovementBrowser(self.unit_of_work_factory), self.history_queries,
                                                        self.dashboard_writes, write_response, self.result_http_mapper)
        self.records_controller = RecordsController(self.dashboard_writes, write_response, self.result_http_mapper)
        self.history_controller = HistoryController(self.history_queries, self.dashboard_writes, write_response,
                                                    self.result_http_mapper)
        self.accounts_controller = AccountsController(CatalogQueries(self.unit_of_work_factory), self.dashboard_writes,
                                                      write_response, self.result_http_mapper)
        self.plan_decisions = PlanDecisions(self.unit_of_work_factory, self.review_queries)
        self.plan_executor = PlanExecutor(self.unit_of_work_factory, self.operations, self.plan_decisions,
                                          PlanTargets(ReviewSubjects()), self.command_serializer,
                                          CompletionReport(self.unit_of_work_factory, self.review_queries),
                                          self.review_queries, self.conversation, self.event_bus, self.id_generator,
                                          CurrencyCatalog())
        self.plan_controller = PlanController(self.plan_decisions, self.plan_executor, self.messages, self.chat_turns,
                                              self.result_http_mapper)
        self.agent_decisions_controller = AgentDecisionsController(self.review_queries, self.result_http_mapper)
        self.unprocessed_controller = UnprocessedController(
            self.unprocessed_queries, UnprocessedRetry(self.unit_of_work_factory, document_files, self.messages,
                                                       self.chat_turns.start),
            self.operations, self.result_http_mapper)
        self.review_controller = ReviewController(self.review_queries,
                                                  ReviewDecisions(self.operations, self.review_queries, self.conversation),
                                                  ReviewReminder(self.unit_of_work_factory, self.operations,
                                                                 self.conversation, self.event_bus, self.clock,
                                                                 self.id_generator, CurrencyCatalog()),
                                                  self.result_http_mapper)
        self.setup_gate = SetupGate(self.setup, self.result_http_mapper)
        # DL-152: the account purge (operations.md §7) and the full export offered before it (FR-DEL-5)
        self.account_purge = AccountPurge(
            self.unit_of_work_factory, InstanceEraser(config.data_dir, config.files_dir, self.unit_of_work_factory),
            self.clock, self.id_generator, self.chat_turns.busy, self._after_purge)
        eraser = InstanceEraser(config.data_dir, config.files_dir, self.unit_of_work_factory)
        self.backup_restore = BackupRestore(   # DL-157
            self.unit_of_work_factory, self.instance_store, eraser, eraser, self.storage, BackupReader(self.codec),
            self.password_hasher, self.clock, self.id_generator, self.chat_turns.busy, self.event_log.forget)
        self.backup_controller = BackupController(self.backup_restore, BackupUploads(config.data_dir).clear(), self.setup,
                                                  self.auth, self.session_cookie, self.result_http_mapper)
        self.purge_controller = PurgeController(
            self.account_purge, FullExport(self.unit_of_work_factory, self.storage, self.codec, self.clock), self.session_cookie,
            self.clock, self.result_http_mapper)
        self.session_guard = SessionGuard(self.auth, self.session_cookie, self.result_http_mapper)
        self.request_error_handler = RequestErrorHandler(self.result_http_mapper)
        self.route_error_handler = RouteErrorHandler(self.result_http_mapper)

    def _after_purge(self) -> None:
        self.setup.forget()
        self.event_log.forget()
        self.backup_restore.forget()   # a backup waiting to be confirmed is deleted too (DL-157)

    @staticmethod
    def _database(path: Path) -> SqliteDatabase:
        return SqliteDatabase(path, RowCodec())

    def start(self) -> Result[None, ErrorDetail]:
        """Checks that must pass before serving: one worker only, in every mode (AD-13, DL-34);
        the instance key is moved to its own volume (DL-162), then exists or is created (architecture.md §4)."""
        guarded = self.single_process_guard.acquire()
        if not guarded.is_success:
            return guarded.propagate()
        moved = self.secret_key_move.run()   # before the key is first read (DL-162)
        if not moved.is_success:
            return moved.propagate()
        key = self.secret_key.fernet()
        if not key.is_success:
            return key.propagate()
        opened = self.instance_store.open_existing()   # nothing to open before setup (DL-37)
        return opened if not opened.is_success else Result.ok(None)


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

    app = FastAPI(title="Finance Assistant", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    _logger.info("instance_ready", extra={"fields": {"store_open": container.instance_store.is_open()}})
    app.state.container = container
    app.include_router(container.health_controller.router)
    app.include_router(container.setup_controller.router)
    app.include_router(container.auth_controller.router)
    app.include_router(container.settings_controller.router)
    app.include_router(container.purge_controller.router)
    app.include_router(container.backup_controller.router)
    app.include_router(container.catalog_controller.router)
    app.include_router(container.analysis_controller.router)
    app.include_router(container.events_controller.router)
    app.include_router(container.messages_controller.router)
    app.include_router(container.undo_controller.router)
    app.include_router(container.plan_controller.router)
    app.include_router(container.movements_controller.router)
    app.include_router(container.history_controller.router)
    app.include_router(container.history_controller.undo_router)
    app.include_router(container.records_controller.router)
    app.include_router(container.accounts_controller.router)
    app.include_router(container.agent_decisions_controller.router)
    app.include_router(container.review_controller.router)
    app.include_router(container.documents_controller.router)
    app.include_router(container.unprocessed_controller.router)
    # Starlette runs the last-added middleware first: the setup gate, then the session guard.
    app.middleware("http")(container.session_guard)
    app.middleware("http")(container.setup_gate)
    app.add_exception_handler(RequestValidationError, container.request_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, container.route_error_handler)  # type: ignore[arg-type]

    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Programmer errors only (conventions.md §2 rule 2). Log the type, never content (AD-21).
        _logger.error("unexpected_error", extra={"fields": {"type": type(exc).__name__, "path": request.url.path}})
        result: Result[None, ErrorDetail] = Result.fail(
            ErrorType.INTERNAL_ERROR, ErrorDetail(code="unexpected", message="Unexpected error.")
        )
        return container.result_http_mapper.to_response(result)

    app.add_exception_handler(Exception, unexpected_error)
    return app

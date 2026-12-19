from __future__ import annotations

from fastapi import APIRouter

from app.adapters.llm.provider_model_catalog import ProviderModelCatalog
from app.adapters.persistence.instance_eraser import InstanceEraser
from app.adapters.support.http_feedback_relay import HttpFeedbackRelay
from app.api.backup_uploads import BackupUploads
from app.api.controllers.accounts_controller import AccountsController
from app.api.controllers.agent_decisions_controller import AgentDecisionsController
from app.api.controllers.analysis_controller import AnalysisController
from app.api.controllers.auth_controller import AuthController
from app.api.controllers.backup_controller import BackupController
from app.api.controllers.catalog_controller import CatalogController
from app.api.controllers.conversations_controller import ConversationsController
from app.api.controllers.documents_controller import DocumentsController
from app.api.controllers.events_controller import EventsController
from app.api.controllers.feedback_controller import FeedbackController
from app.api.controllers.health_controller import HealthController
from app.api.controllers.history_controller import HistoryController
from app.api.controllers.me_controller import MeController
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
from app.application.auth.account_service import AccountService
from app.application.auth.login_rate_limiter import LoginRateLimiter
from app.application.auth.owner_to_user_move import OwnerToUserMove
from app.application.auth.password_login import PasswordLogin
from app.application.auth.session_issuer import SessionIssuer
from app.application.auth.user_directory import UserDirectory
from app.application.catalog.catalog_queries import CatalogQueries
from app.application.catalog.catalog_service import CatalogService
from app.application.classification.hint_service import HintService
from app.application.conversation.message_rating import MessageRating
from app.application.dashboard.dashboard_writes import DashboardWrites
from app.application.export.backup_reader import BackupReader
from app.application.operations.account_purge import AccountPurge
from app.application.operations.backup_restore import BackupRestore
from app.application.query.movement_browser import MovementBrowser
from app.application.review.review_decisions import ReviewDecisions
from app.application.review.review_reminder import ReviewReminder
from app.application.settings.capabilities_service import CapabilitiesService
from app.application.settings.settings_service import SettingsService
from app.application.settings.usage_report import UsageReport
from app.application.setup.setup_service import SetupService
from app.application.support.diagnostics_report import DiagnosticsReport
from app.application.support.feedback_sender import FeedbackSender
from app.application.unprocessed.unprocessed_retry import UnprocessedRetry
from app.composition.agent_module import AgentModule
from app.composition.insights_module import InsightsModule
from app.composition.intake_module import IntakeModule
from app.composition.ledger_module import LedgerModule
from app.composition.platform_module import PlatformModule
from app.domain.rules.card_number_masker import CardNumberMasker
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.timezone_catalog import TimezoneCatalog


class ApiModule:
    """The owner's side (api.md): setup, login and settings, the dashboard's writes, the account purge and the
    restore, and one controller per route group, with the gates every request passes."""

    def __init__(self, p: PlatformModule, ledger: LedgerModule, intake: IntakeModule, insights: InsightsModule,
                 agent: AgentModule) -> None:
        config, mapper = p.config, ResultHttpMapper()
        self.result_http_mapper = mapper
        # DL-173: users log in by email and password; sessions belong to a user
        self.users = UserDirectory(p.unit_of_work_factory, p.password_hasher, p.clock, p.id_generator)
        self.owner_to_user_move = OwnerToUserMove(p.unit_of_work_factory, p.clock, p.id_generator)
        self.setup = SetupService(p.instance_store, p.unit_of_work_factory, ledger.instance_initializer,
                                  ledger.catalog_seeder, ledger.operations, self.users, CurrencyCatalog(),
                                  TimezoneCatalog(), p.clock, p.id_generator)
        self.auth = SessionIssuer(p.unit_of_work_factory, p.clock, p.id_generator)
        self.password_login = PasswordLogin(p.unit_of_work_factory, p.password_hasher, LoginRateLimiter(p.clock),
                                            self.users)
        self.account = AccountService(self.users, self.auth, p.password_hasher)
        self.capabilities = CapabilitiesService(p.unit_of_work_factory, ledger.operations, p.secrets,
                                                ProviderModelCatalog(p.chat_models.gate))
        self.settings = SettingsService(p.unit_of_work_factory, ledger.operations, self.capabilities, p.clock)
        self.session_cookie = SessionCookie()
        self.dashboard_writes = DashboardWrites(ledger.operations, p.unit_of_work_factory, p.money)
        # DL-152: the account purge (operations.md §7) and the full export offered before it (FR-DEL-5)
        self.account_purge = AccountPurge(
            p.unit_of_work_factory, InstanceEraser(config.data_dir, config.files_dir, p.unit_of_work_factory),
            p.clock, p.id_generator, agent.chat_turns.busy, self._after_purge)
        eraser = InstanceEraser(config.data_dir, config.files_dir, p.unit_of_work_factory)
        self.backup_restore = BackupRestore(   # DL-157
            p.unit_of_work_factory, p.instance_store, eraser, eraser, p.storage, BackupReader(p.codec),
            self.users, p.clock, p.id_generator, agent.chat_turns.busy, p.event_log.forget)
        self._event_log = p.event_log

        write_response = WriteResponse(ledger.review_queries, mapper)
        self.health_controller = HealthController(mapper)
        self.setup_controller = SetupController(self.setup, self.auth, self.capabilities, self.session_cookie,
                                                self.account, CurrencyCatalog(), mapper)
        self.auth_controller = AuthController(self.password_login, self.auth, self.session_cookie, mapper)
        self.me_controller = MeController(self.account, mapper)
        self.conversations_controller = ConversationsController(intake.conversations, intake.conversation_titler, mapper)   # DL-175
        self.feedback_controller = FeedbackController(
            FeedbackSender(HttpFeedbackRelay(p.config.feedback_url), CardNumberMasker(),   # DL-175
                           DiagnosticsReport(p.unit_of_work_factory, p.clock)), mapper)   # DL-178
        self.events_controller = EventsController(p.event_log, self.auth, self.session_cookie)
        self.catalog_controller = CatalogController(CatalogService(p.unit_of_work_factory, ledger.operations),
                                                    HintService(p.unit_of_work_factory, ledger.operations), mapper)
        self.settings_controller = SettingsController(self.settings, UsageReport(p.unit_of_work_factory), p.clock,
                                                      mapper)
        self.analysis_controller = AnalysisController(insights.query_engine, insights.excel_exporter, intake.messages,
                                                      mapper)
        self.documents_controller = DocumentsController(intake.document_files, mapper)
        self.messages_controller = MessagesController(intake.messages, agent.chat_turns, ledger.review_queries,
                                                      intake.document_files, MessageRating(intake.conversation), mapper)
        self.undo_controller = UndoController(ledger.operations, mapper)
        self.movements_controller = MovementsController(MovementBrowser(p.unit_of_work_factory),
                                                        insights.history_queries, self.dashboard_writes,
                                                        write_response, mapper)
        self.records_controller = RecordsController(self.dashboard_writes, write_response, mapper)
        self.history_controller = HistoryController(insights.history_queries, self.dashboard_writes, write_response,
                                                    mapper)
        self.accounts_controller = AccountsController(CatalogQueries(p.unit_of_work_factory), self.dashboard_writes,
                                                      write_response, mapper)
        self.plan_controller = PlanController(agent.plan_decisions, agent.plan_executor, intake.messages,
                                              agent.chat_turns, mapper)
        self.agent_decisions_controller = AgentDecisionsController(ledger.review_queries, mapper)
        self.unprocessed_controller = UnprocessedController(
            intake.unprocessed_queries, UnprocessedRetry(p.unit_of_work_factory, intake.document_files,
                                                         intake.messages, agent.chat_turns.start),
            ledger.operations, mapper)
        self.review_controller = ReviewController(
            ledger.review_queries, ReviewDecisions(ledger.operations, ledger.review_queries, intake.conversation),
            ReviewReminder(p.unit_of_work_factory, ledger.operations, intake.conversation, p.event_bus, p.clock,
                           p.id_generator),
            mapper)
        self.backup_controller = BackupController(self.backup_restore, BackupUploads(config.data_dir).clear(),
                                                  self.setup, self.auth, self.session_cookie, self.account, mapper)
        self.purge_controller = PurgeController(self.account_purge, insights.full_export, self.session_cookie,
                                                p.clock, mapper)
        self.setup_gate = SetupGate(self.setup, mapper)
        self.session_guard = SessionGuard(self.auth, self.session_cookie, mapper)
        self.request_error_handler = RequestErrorHandler(mapper)
        self.route_error_handler = RouteErrorHandler(mapper)

    def routers(self) -> list[APIRouter]:
        """Every route group, in the order they are mounted."""
        return [self.health_controller.router, self.setup_controller.router, self.auth_controller.router,
                self.me_controller.router,
                self.settings_controller.router, self.purge_controller.router, self.backup_controller.router,
                self.catalog_controller.router, self.analysis_controller.router, self.events_controller.router,
                self.messages_controller.router, self.conversations_controller.router, self.feedback_controller.router, self.undo_controller.router, self.plan_controller.router,
                self.movements_controller.router, self.history_controller.router,
                self.history_controller.undo_router, self.records_controller.router,
                self.accounts_controller.router, self.agent_decisions_controller.router,
                self.review_controller.router, self.documents_controller.router, self.unprocessed_controller.router]

    def _after_purge(self) -> None:
        self.setup.forget()
        self._event_log.forget()
        self.backup_restore.forget()   # a backup waiting to be confirmed is deleted too (DL-157)

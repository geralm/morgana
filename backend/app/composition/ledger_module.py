from __future__ import annotations

from pathlib import Path

from app.application.automatic.agent_decider import AgentDecider
from app.application.catalog.catalog_seeder import CatalogSeeder
from app.application.classification.classification_follow_ups import ClassificationFollowUps
from app.application.classification.hint_book import HintBook
from app.application.classification.hint_recorder import HintRecorder
from app.application.matching.registration_matcher import RegistrationMatcher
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
    ReplaceItemsHandler,
    RestoreHandler,
    SetTypeHandler,
    SoftDeleteHandler,
)
from app.application.operations.commands.movements import (
    AttachEvidenceCommand,
    EditFieldsCommand,
    LinkCommand,
    RegisterMovementsCommand,
    ReplaceItemsCommand,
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
from app.application.plans.plan_targets import PlanTargets
from app.application.review.card_builder import CardBuilder
from app.application.review.card_invalidator import CardInvalidator
from app.application.review.review_item_factory import ReviewItemFactory
from app.application.review.review_queries import ReviewQueries
from app.application.review.review_subjects import ReviewSubjects
from app.composition.platform_module import PlatformModule
from app.domain.models.enums import UnprocessedStatus
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.field_merger import FieldMerger
from app.domain.rules.movement_matcher import MatchWindow
from app.domain.rules.movement_validator import MovementValidator
from app.domain.rules.standard_catalog import StandardCatalog
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.timezone_catalog import TimezoneCatalog

PROMPTS = Path(__file__).resolve().parent.parent / "agents" / "prompts"


class LedgerModule:
    """The one write path (rule 1) and what it needs: commands and their handlers, the executor and the
    registration workflow, review cards, and instance seeding (operations.md)."""

    def __init__(self, p: PlatformModule) -> None:
        self.command_serializer = CommandSerializer(p.codec)
        for command_type in (UndoGroupCommand, RevertRecordCommand, RecordDocumentCommand, SubmitPlanCommand,
                             ResolveReviewCommand, DismissReviewCommand, ResolveBatchCommand):
            self.command_serializer.register(command_type)
        self.dispatcher = CommandDispatcher()
        resolve_review = ResolveReviewHandler(self.dispatcher, self.command_serializer)
        classification_cards = ClassificationFollowUps(p.text_normalizer)
        self.review_queries = ReviewQueries(p.unit_of_work_factory, CardBuilder(), CurrencyCatalog(), PlanCardBuilder())
        for command_type, handler in (
            (RegisterMovementsCommand, RegisterMovementsHandler(LinkHandler(), classification_cards)),
            (AttachEvidenceCommand, AttachEvidenceHandler(FieldMerger(), classification_cards)),
            (ReplaceItemsCommand, ReplaceItemsHandler(classification_cards)),
            (EditFieldsCommand, EditFieldsHandler(p.text_normalizer, HintRecorder())),
            (SetTypeCommand, SetTypeHandler()),
            (SoftDeleteCommand, SoftDeleteHandler()),
            (RestoreCommand, RestoreHandler()),
            (LinkCommand, LinkHandler()),
            (UnlinkCommand, UnlinkHandler()),
            (CreateAccountCommand, CreateAccountHandler(p.text_normalizer)),
            (UpdateAccountCommand, UpdateAccountHandler(p.text_normalizer)),
            (CreateCategoryCommand, CreateCategoryHandler(p.text_normalizer)),
            (UpdateSettingsCommand, UpdateSettingsHandler(CurrencyCatalog(), TimezoneCatalog())),
            (InitializeInstanceCommand, InitializeInstanceHandler()),
            (SeedCatalogCommand, SeedCatalogHandler(StandardCatalog())),
            (RenameCategoryCommand, RenameCategoryHandler(p.text_normalizer)),
            (SetCategoryActiveCommand, SetCategoryActiveHandler()),
            (ClassifyCommand, ClassifyHandler(p.text_normalizer, HintRecorder())),
            (UpdateHintCommand, UpdateHintHandler(p.text_normalizer, HintRecorder())),
            (DeleteHintCommand, DeleteHintHandler()),
            (CreateEquivalenceGroupCommand, CreateEquivalenceGroupHandler(p.text_normalizer)),
            (DeleteEquivalenceGroupCommand, DeleteEquivalenceGroupHandler()),
            (UpdateEquivalenceGroupCommand, UpdateEquivalenceGroupHandler(p.text_normalizer)),
            (StoreHintEmbeddingsCommand, StoreHintEmbeddingsHandler()),
            (UndoGroupCommand, UndoGroupHandler(UndoPlanner(p.codec))),
            (RevertRecordCommand, RevertRecordHandler(UndoPlanner(p.codec))),
            (RecordDocumentCommand, RecordDocumentHandler(p.text_normalizer)),
            (InvalidatePlanStepCommand, InvalidatePlanStepHandler(ReviewItemFactory(p.clock, p.id_generator))),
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
        review_item_factory = ReviewItemFactory(p.clock, p.id_generator)
        authorizer, card_masker = ModeAuthorizer(), CardNumberMasker()
        executor = OperationExecutor(
            p.unit_of_work_factory, self.dispatcher, authorizer, review_item_factory,
            self.command_serializer, p.event_bus, MovementValidator(), card_masker, p.codec,
            p.clock, p.id_generator, self.review_queries, CardInvalidator(p.clock))
        self.agent_decider = AgentDecider(p.agent_llm, (PROMPTS / "decide.md").read_text(encoding="utf-8"))
        registration = RegistrationWorkflow(
            p.unit_of_work_factory, executor, authorizer,
            RegistrationMatcher(p.text_normalizer, MatchWindow(), CurrencyCatalog()), self.agent_decider,
            review_item_factory, self.command_serializer, card_masker, self.review_queries, p.clock)
        self.operations = OperationsService(executor, registration)
        self.instance_initializer = InstanceInitializer(self.operations)
        self.catalog_seeder = CatalogSeeder(self.operations)
        self.hint_book = HintBook(p.unit_of_work_factory)

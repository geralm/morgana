from __future__ import annotations

from enum import Enum
from typing import Any

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.commands.catalog import (
    CreateAccountCommand,
    CreateCategoryCommand,
    InitializeInstanceCommand,
    SeedCatalogCommand,
)
from app.application.operations.commands.classification import (
    CreateEquivalenceGroupCommand,
    DeleteEquivalenceGroupCommand,
    DeleteHintCommand,
    StoreHintEmbeddingsCommand,
    UpdateHintCommand,
)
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
from app.application.operations.commands.movements import LinkCommand
from app.application.operations.commands.review import (
    DecideReviewCommand,
    DismissReviewCommand,
    RecordReviewReminderCommand,
    ResolveBatchCommand,
    ResolveReviewCommand,
    ReviseDecisionCommand,
)
from app.application.operations.commands.undo import UndoGroupCommand
from app.application.operations.commands.plans import InvalidatePlanStepCommand, RecordPlanOutcomeCommand
from app.application.operations.commands.catalog import UpdateAccountCommand
from app.application.operations.commands.classification import UpdateEquivalenceGroupCommand
from app.application.operations.context import Context
from app.domain.models.enums import Actor, Mode, ReviewKind
from app.shared.result import ErrorDetail, ErrorType, Result


class Decision(Enum):
    EXECUTE = "execute"
    PROPOSE = "propose"   # becomes a review item; nothing else is written


class ModeAuthorizer:
    """Decides what a command may do in the current mode (operations.md §2, FR-MOD-1, NFR-1).

    The agent graph binds tools per mode too (Epic 2); this is the second guard.
    """

    # Ingestion bookkeeping runs as the system in every mode (operations.md §2).
    _SYSTEM_ONLY = (InitializeInstanceCommand, SeedCatalogCommand, RecordDocumentCommand, RecordReviewReminderCommand,
                    RecordFileCommand, RecordDocumentResultCommand, RecordUnprocessedCommand, StoreHintEmbeddingsCommand,
                    MarkUnprocessedRetriedCommand, DiscardDocumentFileCommand, EndUnprocessedRetriesCommand)
    _EXECUTOR_ONLY = (InvalidatePlanStepCommand, RecordPlanOutcomeCommand)
    _OWNER_ONLY = (DismissReviewCommand, ResolveBatchCommand, DismissUnprocessedCommand, ResolveUnprocessedCommand,
                   ReviseDecisionCommand)

    def before(self, command: Any, ctx: Context, mode: Mode) -> Result[Decision, ErrorDetail]:
        """Checked before anything runs. Agent writes are validated first, then proposed (DL-9)."""
        if isinstance(command, self._SYSTEM_ONLY) and ctx.actor is not Actor.SYSTEM:
            return self._forbidden("This operation is reserved to the system.")
        if ctx.actor is Actor.SYSTEM and not isinstance(command, self._SYSTEM_ONLY):
            return self._forbidden("The system actor only performs bookkeeping.")
        if isinstance(command, self._OWNER_ONLY) and ctx.actor not in (Actor.USER_CHAT, Actor.USER_DASHBOARD):
            return self._forbidden("Only the owner sets cards or unprocessed items aside, confirms cards together, "
                                   "marks an item entered by hand, or reviews an agent decision.")
        if isinstance(command, self._EXECUTOR_ONLY):
            # FR-MOD-3, DL-114: the plan executor's bookkeeping (out-of-date steps, how the plan ran)
            if ctx.actor is not Actor.PLAN_EXECUTOR:
                return self._forbidden("Only the plan executor records how a plan runs.")
            return Result.ok(Decision.EXECUTE)
        if isinstance(command, SubmitPlanCommand):
            # Plans are Planning Mode output (agents.md §3); they change no financial data.
            if ctx.actor is Actor.AGENT and mode is not Mode.PLANNING:
                return self._forbidden("Plans are submitted in Planning Mode only.")
            return Result.ok(Decision.EXECUTE)
        if isinstance(command, DecideReviewCommand):
            # DL-101: only the agent settles a card itself, and only in Automatic Mode (FR-DUP-4, FR-MOV-3).
            if ctx.actor.acts_for_agent and mode is Mode.AUTOMATIC:
                return Result.ok(Decision.EXECUTE)
            return self._forbidden("Only the agent decides a card itself, in Automatic Mode.")
        if getattr(command, "preview", False):
            return Result.ok(Decision.EXECUTE)          # a preview writes nothing (FR-EDT-4), in any mode
        if not ctx.actor.acts_for_agent:
            return Result.ok(Decision.EXECUTE)          # owner actions need no mode approval (FR-DSH-3)
        # The agent, or the plan executor in the mode the owner chose on the plan card (operations.md §2, FR-MOD-2)
        if mode is Mode.PLANNING:
            return self._forbidden("Planning Mode does not allow changes.")
        if self._contains(command, ResolveReviewCommand):
            return Result.ok(Decision.PROPOSE)          # DL-51: words never resolve a card on their own
        if self._creates_structure(command) or mode is Mode.PILOT:
            return Result.ok(Decision.PROPOSE)          # FR-MOV-7, FR-CLS-2; Pilot: every agent write
        return Result.ok(Decision.EXECUTE)              # Automatic

    def propose_instead_of_failing(self, command: Any, ctx: Context, mode: Mode, error: ErrorDetail) -> bool:
        """An agent link over the VAL-2 limit (DL-8), or an agent undo that would overwrite later
        changes (DL-11), becomes a proposal in every mode except Planning."""
        if not ctx.actor.acts_for_agent or mode is Mode.PLANNING:
            return False
        return ((error.details.get("rule") == "VAL-2" and self._contains(command, LinkCommand))
                or (error.code == "undo_conflicts" and self._contains(command, UndoGroupCommand)))

    def proposal_kind(self, command: Any) -> ReviewKind:
        if isinstance(command, CreateAccountCommand):
            return ReviewKind.ACCOUNT_PROPOSAL
        if isinstance(command, CreateCategoryCommand):
            return ReviewKind.CATEGORY_PROPOSAL
        if isinstance(command, CreateEquivalenceGroupCommand):
            return ReviewKind.EQUIVALENCE_PROPOSAL
        return ReviewKind.PROPOSED_CHANGE

    def _creates_structure(self, command: Any) -> bool:
        """Accounts and categories (FR-MOV-7, FR-CLS-2); hints, which the owner confirms on a card (FR-CLS-4);
        equivalence groups (FR-CLS-9)."""
        return any(self._contains(command, t) for t in (CreateAccountCommand, CreateCategoryCommand,
                                                        UpdateHintCommand, DeleteHintCommand,
                                                        CreateEquivalenceGroupCommand, DeleteEquivalenceGroupCommand,
                                                        UpdateAccountCommand, UpdateEquivalenceGroupCommand))

    def _contains(self, command: Any, command_type: type) -> bool:
        if isinstance(command, BulkCommand):
            return any(self._contains(c, command_type) for c in command.commands)
        return isinstance(command, command_type)

    @staticmethod
    def _forbidden(message: str) -> Result[Decision, ErrorDetail]:
        return Result.fail(ErrorType.UNAUTHORIZED, ErrorDetail("mode_forbidden", message))

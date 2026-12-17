from __future__ import annotations

from enum import Enum
from typing import Any

from app.application.operations.command_policy import DEFAULT_POLICY, CommandPolicy, Runner
from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.context import Context
from app.domain.models.enums import Actor, Mode, ReviewKind
from app.shared.result import ErrorDetail, ErrorType, Result


class Decision(Enum):
    EXECUTE = "execute"
    PROPOSE = "propose"   # becomes a review item; nothing else is written


class ModeAuthorizer:
    """Decides what a command may do in the current mode (operations.md §2, FR-MOD-1, NFR-1, rule 3).

    Reads the `CommandPolicy` each command class declares. The agent graph binds tools per mode too (Epic 2);
    this is the second guard.
    """

    def before(self, command: Any, ctx: Context, mode: Mode) -> Result[Decision, ErrorDetail]:
        """Checked before anything runs. Agent writes are validated first, then proposed (DL-9)."""
        runner = self.policy(command).runner
        if runner is Runner.SYSTEM and ctx.actor is not Actor.SYSTEM:
            return self._forbidden("This operation is reserved to the system.")
        if ctx.actor is Actor.SYSTEM and runner is not Runner.SYSTEM:
            return self._forbidden("The system actor only performs bookkeeping.")
        if runner is Runner.OWNER and ctx.actor not in (Actor.USER_CHAT, Actor.USER_DASHBOARD):
            return self._forbidden("Only the owner sets cards or unprocessed items aside, confirms cards together, "
                                   "marks an item entered by hand, or reviews an agent decision.")
        if runner is Runner.PLAN_EXECUTOR:
            # FR-MOD-3, DL-114: the plan executor's bookkeeping (out-of-date steps, how the plan ran)
            if ctx.actor is not Actor.PLAN_EXECUTOR:
                return self._forbidden("Only the plan executor records how a plan runs.")
            return Result.ok(Decision.EXECUTE)
        if runner is Runner.PLANNER:
            # Plans are Planning Mode output (agents.md §3); they change no financial data.
            if ctx.actor is Actor.AGENT and mode is not Mode.PLANNING:
                return self._forbidden("Plans are submitted in Planning Mode only.")
            return Result.ok(Decision.EXECUTE)
        if runner is Runner.AUTOMATIC_AGENT:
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
        policies = self._policies(command)
        if any(p.resolves_card for p in policies):
            return Result.ok(Decision.PROPOSE)          # DL-51: words never resolve a card on their own
        if any(p.creates_structure for p in policies) or mode is Mode.PILOT:
            return Result.ok(Decision.PROPOSE)          # FR-MOV-7, FR-CLS-2; Pilot: every agent write
        return Result.ok(Decision.EXECUTE)              # Automatic

    def propose_instead_of_failing(self, command: Any, ctx: Context, mode: Mode, error: ErrorDetail) -> bool:
        """An agent link over the VAL-2 limit (DL-8), or an agent undo that would overwrite later
        changes (DL-11), becomes a proposal in every mode except Planning (`CommandPolicy.proposes_on`)."""
        if not ctx.actor.acts_for_agent or mode is Mode.PLANNING:
            return False
        reasons = {error.code, error.details.get("rule")}
        return any(reasons & p.proposes_on for p in self._policies(command))

    def proposal_kind(self, command: Any) -> ReviewKind:
        return self.policy(command).proposal_kind

    @staticmethod
    def policy(command: Any) -> CommandPolicy:
        declared = getattr(type(command), "policy", DEFAULT_POLICY)
        return declared if isinstance(declared, CommandPolicy) else DEFAULT_POLICY

    def _policies(self, command: Any) -> list[CommandPolicy]:
        """The policy of the command and, in a bulk, of every command inside it."""
        if isinstance(command, BulkCommand):
            return [p for c in command.commands for p in self._policies(c)]
        return [self.policy(command)]

    @staticmethod
    def _forbidden(message: str) -> Result[Decision, ErrorDetail]:
        return Result.fail(ErrorType.UNAUTHORIZED, ErrorDetail("mode_forbidden", message))

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.domain.models.enums import ReviewKind


class Runner(Enum):
    """Who may run a command (operations.md §2)."""

    ANYONE = "anyone"                    # the owner; the agent and the plan executor within the mode's rules
    SYSTEM = "system"                    # ingestion and instance bookkeeping, in every mode
    OWNER = "owner"                      # the owner only, from chat or the dashboard
    PLAN_EXECUTOR = "plan_executor"      # the plan executor's own bookkeeping (FR-MOD-3, DL-114)
    PLANNER = "planner"                  # plans: the agent only in Planning Mode (agents.md §3); never data changes
    AUTOMATIC_AGENT = "automatic_agent"  # the agent settling a card itself, in Automatic Mode only (DL-101)


@dataclass(frozen=True)
class CommandPolicy:
    """What a command declares about itself for `ModeAuthorizer` (FR-MOD-1, NFR-1, rule 3).

    Every command class has `policy: ClassVar[CommandPolicy]`; a command that declares none gets this default:
    anyone may run it, and an agent's write follows the mode (proposed in Pilot, run in Automatic).
    """

    runner: Runner = Runner.ANYONE
    creates_structure: bool = False      # an agent write is always proposed (FR-MOV-7, FR-CLS-2, FR-CLS-4, FR-CLS-9)
    resolves_card: bool = False          # an agent write is always proposed: words never resolve a card (DL-51)
    proposes_on: frozenset[str] = frozenset()   # failure rules or codes an agent write turns into a proposal
    proposal_kind: ReviewKind = ReviewKind.PROPOSED_CHANGE


DEFAULT_POLICY = CommandPolicy()

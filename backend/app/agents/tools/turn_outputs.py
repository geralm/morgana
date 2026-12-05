from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TurnOutputs:
    """What one assistant turn produced besides its words: query results the turn can chart (by reference),
    and attachments for the reply (charts, export links, DL-83)."""

    results: dict[str, tuple[str, Any]] = field(default_factory=dict)   # ref → (query kind, QueryResult)
    attachments: list[dict[str, Any]] = field(default_factory=list)
    planned_steps: list[dict[str, Any]] = field(default_factory=list)   # Planning: a file's would-be commands (AC-8)
    plan_id: str | None = None   # the plan this turn submitted or revised (FR-MOD-2)

    def remember(self, kind: str, result: Any) -> str:
        ref = f"r{len(self.results) + 1}"
        self.results[ref] = (kind, result)
        return ref

    def attach(self, attachment: dict[str, Any]) -> None:
        self.attachments.append(attachment)

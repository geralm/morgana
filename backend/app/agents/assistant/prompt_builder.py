from __future__ import annotations

from pathlib import Path
from string import Template

from app.agents.tools.turn_context import TurnContext
from app.domain.models.enums import Mode


class PromptBuilder:
    """Fills `prompts/assistant.md` with the turn facts (agents.md §3 "System prompt rules")."""

    TEMPLATE = Path(__file__).resolve().parent.parent / "prompts" / "assistant.md"
    MODE_RULES = {
        Mode.PLANNING: "Planning Mode: you cannot change any record. Describe what you would do and, "
                       "when the user wants changes, call submit_plan with the steps.",
        Mode.PILOT: "Pilot Mode: your changes become proposals the owner approves one by one. "
                    "After a write, say it is waiting for approval.",
        Mode.AUTOMATIC: "Automatic Mode: your changes are saved directly and can be undone. "
                        "Say briefly what you saved.",
    }

    def __init__(self) -> None:
        self._template = Template(self.TEMPLATE.read_text(encoding="utf-8"))

    def system_prompt(self, turn: TurnContext) -> str:
        facts = turn.facts
        default = next((name for name, id in facts.accounts.items() if id == facts.default_account_id), "none")
        return self._template.substitute(
            today=facts.today.isoformat(), currency=facts.home_currency, mode=facts.mode.value,
            accounts=", ".join(facts.accounts) or "none", default_account=default,
            mode_rules=self.MODE_RULES[facts.mode])

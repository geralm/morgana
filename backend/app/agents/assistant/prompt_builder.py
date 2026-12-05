from __future__ import annotations

import json
from pathlib import Path
from string import Template

from app.agents.tools.turn_context import TurnContext
from app.domain.models.enums import Mode


class PromptBuilder:
    """Fills `prompts/assistant.md` with the turn facts (agents.md §3 "System prompt rules")."""

    TEMPLATE = Path(__file__).resolve().parent.parent / "prompts" / "assistant.md"
    ANSWERING = ("This message answers review card $id: call list_review_items to read it, then "
                 "propose_resolution with the option the owner chose.")
    MODE_RULES = {
        Mode.PLANNING: ("Planning Mode: you cannot change any record or decide review cards; nothing is saved. "
                        "When the user wants changes, call submit_plan once with all of them: each step is the write "
                        "tool you would call and its exact arguments, with one short line the owner reads. When a "
                        "step only makes sense after another, list that step in depends_on (your steps are s1, s2, "
                        "… in order). Files sent in this message are already the plan's first steps (f1, f2, …): "
                        "do not add them again. Reads and questions need no plan. After submit_plan, say in a few "
                        "words what the plan would do: the owner runs it from the plan card (Automatic or Pilot) "
                        "or answers it in words. Never say anything was saved."),
        Mode.PILOT: "Pilot Mode: your changes become proposals the owner approves one by one. "
                    "After a write, say it is waiting for approval.",
        Mode.AUTOMATIC: "Automatic Mode: your changes are saved directly and can be undone. "
                        "Say briefly what you saved. When a reference has several candidates, still pass all their "
                        "ids: the app picks one and the tool result says `decided_by_agent`; say which one was "
                        "chosen and that the owner can review it. A report of everything done is shown under your "
                        "reply: do not repeat it item by item. To delete a whole period ('everything from March') "
                        "call delete_matching once and repeat its summary.",
    }

    PLAN_ANSWERING = ("This message answers plan $id: revise it by calling submit_plan with plan_id \"$id\", the "
                      "summary and all your steps again as they should now be (the files' steps are kept).")

    DOCUMENTS = ("The owner's files in this message were just processed. Facts, one per file (JSON):\n$facts\n"
                 "Summarize each file from these facts only (DL-59): what was registered, proposed or planned, "
                 "how many items, which values could not be read (quote `printed` and say why: `ambiguous` means the "
                 "number could be read two ways, `several_numbers` means more than one number was printed), and "
                 "what the owner should do next. A file that was not processed: give its `reason_text`. The "
                 "facts hold no totals: do not state amounts. The review cards appear under your reply.")

    def __init__(self) -> None:
        self._template = Template(self.TEMPLATE.read_text(encoding="utf-8"))

    def _answering(self, turn: TurnContext) -> str:
        if not turn.answering:
            return ""
        if turn.answers_plan:   # DL-110: words on a plan card revise the same plan (in Planning, where it is bound)
            return Template(self.PLAN_ANSWERING).substitute(id=turn.answering) if turn.facts.mode is Mode.PLANNING else ""
        return Template(self.ANSWERING).substitute(id=turn.answering) if turn.facts.mode is not Mode.PLANNING else ""

    def system_prompt(self, turn: TurnContext) -> str:
        facts = turn.facts
        default = next((name for name, id in facts.accounts.items() if id == facts.default_account_id), "none")
        return self._template.substitute(
            today=facts.today.isoformat(), currency=facts.home_currency, mode=facts.mode.value,
            accounts=", ".join(facts.accounts) or "none", default_account=default,
            mode_rules=self.MODE_RULES[facts.mode],
            answering=self._answering(turn),
            documents=Template(self.DOCUMENTS).substitute(facts=json.dumps(list(turn.documents), ensure_ascii=False))
            if turn.documents else "")

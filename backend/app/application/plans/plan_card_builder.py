from __future__ import annotations

from typing import Any

from app.application.review.cards.card_message import CardValues
from app.application.review.cards.card_wording import CardWording
from app.domain.models.enums import PlanStatus
from app.domain.models.plan import Plan


class PlanCardBuilder:
    """A plan as a card (api.md §4, `type: "plan"`, FR-MOD-2): its summary, its steps as readable lines, and the
    choices Automatic · Pilot · keep refining, plus a free-text answer while it is a draft. A plan that ran shows
    how it ran and each step's outcome (DL-114)."""

    OPTIONS = ("automatic", "pilot", "refine")

    def build(self, plan: Plan, text: CardWording) -> dict[str, Any]:
        draft = plan.status is PlanStatus.DRAFT
        outcome = plan.outcome_json or {}
        steps = {s.get("step_id"): s for s in outcome.get("steps", [])}
        return {
            "id": plan.id, "type": "plan", "kind": "plan", "version": plan.version,
            "status": "open" if draft else "resolved",
            "title": CardValues.json(text.t("plan.title")), "body": plan.summary, "evidence": [],
            "options": [{"id": o, "label": CardValues.json(text.t(f"plan.option.{o}")), "primary": o == "automatic"}
                        for o in self.OPTIONS] if draft else [],
            "allows_text_reply": draft, "batchable": False, "decided_by": None, "revisable": False, "warning": None,
            "created_at": plan.created_at, "message_id": plan.message_id,
            "resolution": None if draft else {"decision": plan.status.value, "label": CardValues.json(text.t(
                f"plan.ran.{outcome.get('mode', 'automatic')}"))},
            "plan": {"steps": [{"step_id": s["step_id"], "description": s.get("description", ""),
                                "depends_on": s.get("depends_on", []),
                                **({"outcome": steps[s["step_id"]]} if s["step_id"] in steps else {})}
                               for s in plan.steps_json],
                     "status": plan.status.value},
        }

"""DL-101, DL-102, DL-108, FR-MOD-5: a decision the agent took in Automatic can be reviewed (another option undoes it
and applies the owner's, as one group) or undone exactly; an undo that would lose a later change asks first."""
from __future__ import annotations

import datetime as dt

from app.application.operations.commands.movements import EditFieldsCommand, NewEvidence
from app.application.operations.commands.review import ReviseDecisionCommand
from app.application.operations.commands.undo import UndoGroupCommand
from app.domain.models.enums import EvidenceKind, Lifecycle, Mode, MovementType, ReviewKind, ReviewStatus, ValueStatus
from tests.conftest import TODAY, Harness, StandIns

YESTERDAY = TODAY - dt.timedelta(days=1)
BOOKKEEPING = frozenset({"version", "updated_at"})


def _active(harness: Harness) -> list[tuple[int | None, str | None, str]]:
    return sorted((m.amount_minor, m.merchant, m.decided_by.value) for m in harness.rows("movements")
                  if m.lifecycle is Lifecycle.ACTIVE)


def _decide_same_purchase(harness: Harness) -> str:
    harness.register(harness.OWNER, 1200, YESTERDAY, note="lunch")
    harness.set_mode(Mode.AUTOMATIC)
    StandIns.install_decider(harness.container, StandIns.Decider("option.same_as"))
    result = harness.register(harness.AGENT, 1250, YESTERDAY, merchant="BAR PEPE", merchant_status=ValueStatus.CONFIRMED,
        evidence=[NewEvidence(document_id=harness.seed_document(), kind=EvidenceKind.PHOTO, field="total",
                              source_text="12,50")])
    [decision] = result.value.details["decisions"]
    return decision["group_id"]


def test_review_replaces_the_decision_in_one_group(harness: Harness) -> None:
    _decide_same_purchase(harness)
    assert _active(harness) == [(1200, "BAR PEPE", "agent")]
    [card] = [r for r in harness.rows("review_items") if r.kind is ReviewKind.UNCERTAIN_MATCH]
    assert card.status is ReviewStatus.RESOLVED and card.resolution_json["decided_by"] == "agent"
    groups = len(harness.rows("operation_groups"))

    result = harness.execute(ReviseDecisionCommand(review_item_id=card.id, card_version=card.card_version,
                                                   option_id="separate"), harness.OWNER)

    assert result.is_success
    assert len(harness.rows("operation_groups")) == groups + 1
    assert _active(harness) == [(1200, None, "user"), (1250, "BAR PEPE", "user")]
    card = harness.get("review_items", card.id)
    assert card.resolution_json["decided_by"] == "user" and card.resolution_json["revised_from"] == "same"
    again = harness.execute(ReviseDecisionCommand(review_item_id=card.id, card_version=card.card_version,
                                                  option_id="same"), harness.OWNER)
    assert again.error_details.code == "not_agent_decision"


def test_undo_restores_exactly(harness: Harness) -> None:
    harness.register(harness.OWNER, 1200, YESTERDAY, note="lunch")
    before = {t: harness.snapshot(BOOKKEEPING)[t] for t in ("movements", "items", "links")}
    group = _decide_same_purchase(harness)
    harness.set_mode(Mode.PILOT)   # the owner's undo works whatever the mode

    assert harness.execute(UndoGroupCommand(group_id=group), harness.OWNER).is_success

    after = {t: harness.snapshot(BOOKKEEPING)[t] for t in ("movements", "items", "links")}
    assert after == before
    # DL-73: not reopened; the amount difference the attach opened (DL-159) goes with its group
    assert {c.status for c in harness.rows("review_items")} == {ReviewStatus.DISMISSED}


def test_undo_asks_before_losing_a_later_change(harness: Harness) -> None:
    for amount, day in ((3000, 6), (5500, 7)):
        harness.register(harness.OWNER, amount, TODAY - dt.timedelta(days=day), note="dinner")
    dinners = [m.id for m in harness.rows("movements")]
    harness.set_mode(Mode.AUTOMATIC)
    StandIns.install_decider(harness.container, StandIns.Decider())
    result = harness.register(harness.AGENT, 1500, type=MovementType.REIMBURSEMENT, note="friend", links_to=dinners)
    [decision] = result.value.details["decisions"]
    [refund] = [m for m in harness.rows("movements") if m.type is MovementType.REIMBURSEMENT]
    harness.execute(EditFieldsCommand(record_type="movement", record_id=refund.id, changes={"note": "Ana"}),
                    harness.OWNER)

    refused = harness.execute(UndoGroupCommand(group_id=decision["group_id"]), harness.OWNER)
    assert refused.error_details.code == "undo_conflicts"
    assert harness.get("movements", refund.id).lifecycle is Lifecycle.ACTIVE

    confirmed = harness.execute(UndoGroupCommand(group_id=decision["group_id"], confirm_overwrite=True), harness.OWNER)
    assert confirmed.is_success
    assert harness.get("movements", refund.id).lifecycle is Lifecycle.DELETED
    assert [link for link in harness.rows("links") if link.lifecycle is Lifecycle.ACTIVE] == []

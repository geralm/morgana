"""Stored commands keep movement ids whole while free text is masked (INV-10, FR-MOV-3, DL-65, DL-72).
This id holds 13 digits in a row once dashes are ignored, so the masker would take it for a card number."""
from __future__ import annotations

from conftest import TODAY

from app.domain.models.enums import Mode, MovementType

CARD_LIKE = "e7269686-0b97-4b5e-a4e9-3073536099"   # + two digits: every id made while the expense is registered


def _expense_with_card_like_id(harness, monkeypatch) -> str:
    generator = harness.container.id_generator
    original, count = generator.new_id, [0]
    def new_id() -> str:
        count[0] += 1
        return f"{CARD_LIKE}{count[0]:02d}"
    monkeypatch.setattr(generator, "new_id", new_id)
    created = harness.register(harness.OWNER, 4000).value.created_ids[0]
    monkeypatch.setattr(generator, "new_id", original)
    assert created.startswith(CARD_LIKE)
    return created


def test_pilot_proposal_keeps_links_and_separate_ids(harness, monkeypatch):
    expense = _expense_with_card_like_id(harness, monkeypatch)
    harness.set_mode(Mode.PILOT)
    result = harness.register(harness.AGENT, 1500, TODAY, type=MovementType.REIMBURSEMENT,
                              note="card 4111 1111 1111 1111", links_to=[expense], separate_from=[expense])
    assert result.is_success, result.error_details
    stored = harness.get("review_items", result.value.review_item_ids[0]).proposed_operation_json["movements"][0]
    assert stored["links_to"] == [expense] and stored["separate_from"] == [expense]
    assert "4111 1111" not in stored["note"]


def test_which_expense_option_links_the_chosen_expense(harness, monkeypatch):
    expense = _expense_with_card_like_id(harness, monkeypatch)
    other = harness.register(harness.OWNER, 3000, note="other dinner").value.created_ids[0]
    result = harness.register(harness.AGENT, 1500, TODAY, type=MovementType.REIMBURSEMENT, links_to=[expense, other])
    card = harness.get("review_items", result.value.review_item_ids[0])
    option = next(o for o in card.candidates_json if o.get("movement_id") == expense)
    assert option["operation"]["movements"][0]["links_to"] == [expense]

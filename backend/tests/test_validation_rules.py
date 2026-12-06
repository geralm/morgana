"""VAL-1–VAL-7 (with DL-6, DL-8, DL-30): failures return the rule ID and write nothing."""
from datetime import date

import pytest

from app.application.operations.commands.movements import LinkCommand
from app.domain.models.enums import LinkKind, Mode, MovementType, ReviewKind


class TestValidationRules:
    @pytest.mark.parametrize("amount", [0, -100])
    def test_val1_amount_must_be_positive(self, harness, amount):
        before = harness.snapshot()
        result = harness.register(harness.OWNER, amount)
        assert result.error_details.details["rule"] == "VAL-1" and harness.snapshot() == before

    def test_val1_pending_amount_is_allowed(self, harness):
        assert harness.register(harness.OWNER, None).value.status.value == "committed"

    def test_val2_reimbursements_are_cumulative(self, harness):
        expense = harness.register(harness.OWNER, 1000).value.created_ids[0]
        # distinct amounts: two equal reimbursements the same day would be matched (FR-DUP-3)
        first, second = (harness.register(harness.OWNER, amount, type=MovementType.REIMBURSEMENT).value.created_ids[0]
                         for amount in (600, 900))
        link = lambda source, confirmed=False: harness.execute(LinkCommand(  # noqa: E731
            kind=LinkKind.REIMBURSEMENT_OF, from_movement_id=source, to_movement_id=expense,
            confirmed_over_limit=confirmed), harness.OWNER)
        assert link(first).is_success
        before = harness.snapshot()
        assert link(second).error_details.details["rule"] == "VAL-2" and harness.snapshot() == before
        assert link(second, confirmed=True).is_success

    def test_val2_agent_overrun_becomes_proposal(self, harness):
        harness.set_mode(Mode.AUTOMATIC)
        expense = harness.register(harness.OWNER, 1000).value.created_ids[0]
        source = harness.register(harness.OWNER, 2000, type=MovementType.REIMBURSEMENT).value.created_ids[0]
        result = harness.execute(LinkCommand(kind=LinkKind.REIMBURSEMENT_OF, from_movement_id=source,
                                             to_movement_id=expense, confirmed_over_limit=True), harness.AGENT)
        assert result.value.status.value == "proposed" and harness.rows("links") == []

    @pytest.mark.parametrize("day, opens_check", [
        (date(2026, 12, 5), True), (date(2025, 12, 3), True), (date(2025, 12, 4), False), (date(2026, 12, 4), False)])
    def test_val3_agent_dates_open_a_check(self, harness, day, opens_check):
        harness.set_mode(Mode.AUTOMATIC)
        result = harness.register(harness.AGENT, day=day).value
        kinds = [harness.get("review_items", i).kind for i in result.review_item_ids]
        kinds = [k for k in kinds if k is not ReviewKind.CLASSIFICATION]   # Epic 6: every agent expense gets one
        assert result.status.value == "committed" and kinds == ([ReviewKind.DATE_CHECK] if opens_check else [])

    def test_val3_owner_dates_count_as_confirmed(self, harness):
        assert harness.register(harness.OWNER, day=date(2027, 6, 1)).value.review_item_ids == ()

    def test_val5_unknown_account(self, harness):
        before = harness.snapshot()
        assert harness.register(harness.OWNER, account_id="missing").error_details.details["rule"] == "VAL-5"
        assert harness.snapshot() == before

    def test_val6_transfer_needs_counter_account(self, harness):
        before = harness.snapshot()
        assert harness.register(harness.OWNER, type=MovementType.TRANSFER).error_details.details["rule"] == "VAL-6"
        assert harness.snapshot() == before

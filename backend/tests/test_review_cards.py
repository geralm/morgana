"""Epic 3 review cards: stale taps (OPS-4, DL-52), batch rules (FR-REV-6), Pilot approval (FR-MOD-1, DL-53)
and resolution in words (FR-REV-4, DL-51). Every decision goes through the operations layer."""
from __future__ import annotations

from typing import Any

from app.application.operations.commands.movements import EditFieldsCommand, SoftDeleteCommand
from app.application.operations.commands.review import (
    BatchChoice,
    DismissReviewCommand,
    ResolveBatchCommand,
    ResolveReviewCommand,
)
from app.application.operations.commands.undo import UndoGroupCommand
from app.domain.models.enums import DecidedBy, Mode, ReviewKind, ReviewStatus
from app.domain.models.review import ReviewItem



def _resolve(harness, item_id: str, version: int, option: str, ctx: Any = None) -> Any:
    return harness.execute(ResolveReviewCommand(review_item_id=item_id, card_version=version, option_id=option),
                           ctx or harness.OWNER)


def _owner_movement(harness) -> str:
    return harness.register(harness.OWNER).value.created_ids[0]


def _seed_classification(harness) -> str:
    """Nothing creates classification items before Epic 6: written straight to the store."""
    now = harness.container.clock.now()
    item = ReviewItem(id=harness.container.id_generator.new_id(), kind=ReviewKind.CLASSIFICATION,
                      candidates_json=[{"id": "confirm", "label": "Groceries", "operation": "none"}],
                      batchable=True, data_version=1, created_at=now, updated_at=now)

    async def add() -> None:
        async with harness.container.unit_of_work_factory.begin() as uow:
            await uow.review_items.add(item)
            await uow.commit()
    harness.sync(add())
    return item.id


class TestStaleCardRejection:
    def test_a_change_to_the_record_outdates_the_card_and_the_old_version_is_refused(self, harness):
        movement = _owner_movement(harness)
        card = harness.execute(SoftDeleteCommand(movement_ids=[movement]), harness.AGENT).value.review_item_ids[0]
        harness.execute(EditFieldsCommand(record_type="movement", record_id=movement, changes={"note": "x"}),
                        harness.OWNER)
        assert harness.get("review_items", card).card_version == 2
        before = harness.snapshot()

        stale = _resolve(harness, card, 1, "approve")

        assert stale.error_details.code == "card_outdated"
        assert stale.error_details.details["current_version"] == 2
        assert harness.snapshot() == before                             # nothing changed
        assert _resolve(harness, card, 2, "approve").value.status.value == "committed"

    def test_unrelated_changes_leave_the_card_alone(self, harness):
        movement = _owner_movement(harness)
        other = harness.register(harness.OWNER, amount=5000).value.created_ids[0]   # a distinct purchase (FR-DUP-3)
        card = harness.execute(SoftDeleteCommand(movement_ids=[movement]), harness.AGENT).value.review_item_ids[0]
        harness.execute(EditFieldsCommand(record_type="movement", record_id=other, changes={"note": "x"}),
                        harness.OWNER)
        assert harness.get("review_items", card).card_version == 1

    def test_undo_never_lowers_a_card_version(self, harness):
        movement = _owner_movement(harness)
        card = harness.execute(SoftDeleteCommand(movement_ids=[movement]), harness.AGENT).value.review_item_ids[0]
        edit = harness.execute(EditFieldsCommand(record_type="movement", record_id=movement, changes={"note": "x"}),
                               harness.OWNER)
        harness.execute(UndoGroupCommand(group_id=edit.value.group_id), harness.OWNER)
        assert harness.get("review_items", card).card_version == 3
        assert _resolve(harness, card, 2, "approve").error_details.code == "card_outdated"


class TestBatchResolveClassificationOnly:
    def test_a_batch_with_a_proposal_is_refused_whole(self, harness):
        classification = _seed_classification(harness)
        proposal = harness.register(harness.AGENT).value.review_item_ids[0]
        before = harness.snapshot()

        refused = harness.execute(ResolveBatchCommand(choices=[
            BatchChoice(review_item_id=classification, card_version=1, option_id="confirm"),
            BatchChoice(review_item_id=proposal, card_version=1, option_id="approve")]), harness.OWNER)

        assert refused.error_details.code == "batch_not_allowed"
        assert refused.error_details.details["ids"] == [proposal]
        assert harness.snapshot() == before

    def test_classification_cards_resolve_together(self, harness):
        ids = [_seed_classification(harness), _seed_classification(harness)]
        done = harness.execute(ResolveBatchCommand(choices=[
            BatchChoice(review_item_id=i, card_version=1, option_id="confirm") for i in ids]), harness.OWNER)
        assert done.value.status.value == "committed"
        assert {harness.get("review_items", i).status for i in ids} == {ReviewStatus.RESOLVED}

    def test_only_the_owner_batches_or_dismisses(self, harness):
        classification = _seed_classification(harness)
        batch = ResolveBatchCommand(choices=[BatchChoice(review_item_id=classification, card_version=1,
                                                          option_id="confirm")])
        assert harness.execute(batch, harness.AGENT).error_details.code == "mode_forbidden"
        dismiss = DismissReviewCommand(review_item_id=classification)
        assert harness.execute(dismiss, harness.AGENT).error_details.code == "mode_forbidden"


class TestPilotProposalCommitsOnlyOnApprove:
    def test_reject_writes_only_the_resolution(self, harness):
        card = harness.register(harness.AGENT).value.review_item_ids[0]
        movements, accounts = len(harness.rows("movements")), len(harness.rows("accounts"))
        audit = {e.id for e in harness.rows("audit")}

        assert _resolve(harness, card, 1, "reject").value.status.value == "committed"

        assert (len(harness.rows("movements")), len(harness.rows("accounts"))) == (movements, accounts)
        new_audit = [e for e in harness.rows("audit") if e.id not in audit]   # finds are ordered by id
        assert {(e.record_type, e.record_id) for e in new_audit} == {("review_item", card)}
        item = harness.get("review_items", card)
        assert item.status is ReviewStatus.RESOLVED and item.resolution_json["decision"] == "rejected"

    def test_approve_stores_the_movement_as_decided_by_the_agent(self, harness):
        card = harness.register(harness.AGENT, amount=1234).value.review_item_ids[0]
        assert harness.rows("movements") == []

        approved = _resolve(harness, card, 1, "approve")

        [movement] = harness.rows("movements")
        assert approved.value.status.value == "committed"
        assert (movement.amount_minor, movement.decided_by) == (1234, DecidedBy.AGENT)
        assert harness.get("review_items", card).resolution_json["decision"] == "approved"
        assert _resolve(harness, card, 1, "approve").error_details.code == "not_open"


class TestLanguageResolutionNeverCommits:
    def test_words_become_a_confirmation_card_in_pilot_and_automatic(self, harness):
        target = harness.register(harness.AGENT).value.review_item_ids[0]
        for mode in (Mode.PILOT, Mode.AUTOMATIC):
            harness.set_mode(mode)
            words = _resolve(harness, target, 1, "approve", harness.AGENT)
            assert words.value.status.value == "proposed"
            confirmation = harness.get("review_items", words.value.review_item_ids[0])
            assert confirmation.kind is ReviewKind.PROPOSED_CHANGE
            assert confirmation.proposed_operation_json["command"] == "resolve_review"
            assert harness.get("review_items", target).status is ReviewStatus.OPEN
            assert harness.rows("movements") == []

        assert _resolve(harness, confirmation.id, 1, "approve").value.status.value == "committed"
        assert harness.get("review_items", target).status is ReviewStatus.RESOLVED
        assert len(harness.rows("movements")) == 1

    def test_planning_refuses_a_resolution_from_words(self, harness):
        target = harness.register(harness.AGENT).value.review_item_ids[0]
        harness.set_mode(Mode.PLANNING)
        before = harness.snapshot()
        assert _resolve(harness, target, 1, "approve", harness.AGENT).error_details.code == "mode_forbidden"
        assert harness.snapshot() == before

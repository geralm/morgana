"""Rule 6, AC-6, FR-EDT-4, DL-11, OPS-3: undo and revert."""
from datetime import date

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.commands.movements import EditFieldsCommand, LinkCommand, SoftDeleteCommand
from app.application.operations.commands.undo import RevertRecordCommand, UndoGroupCommand
from app.domain.models.enums import Lifecycle, LinkKind, MovementType
from app.domain.models.filter import Filter

BOOKKEEPING = frozenset({"version", "updated_at"})


class TestUndoRoundTrip:
    def _linked_pair(self, harness):
        expense = harness.register(harness.OWNER, 4000).value.created_ids[0]
        refund = harness.register(harness.OWNER, 1000, date(2026, 12, 4), MovementType.REIMBURSEMENT).value.created_ids[0]
        harness.execute(LinkCommand(kind=LinkKind.REIMBURSEMENT_OF, from_movement_id=refund, to_movement_id=expense),
                        harness.OWNER)
        return expense, refund

    def test_undo_bulk_delete_restores_records_and_links_exactly(self, harness):
        expense, refund = self._linked_pair(harness)
        before = {t: rows for t, rows in harness.snapshot(BOOKKEEPING).items() if t in ("movements", "links", "items")}
        deleted = harness.execute(BulkCommand(label="Delete", commands=[SoftDeleteCommand(movement_ids=[expense, refund])]),
                                  harness.OWNER).value
        assert deleted.summary.records_affected == 2 and deleted.summary.links_removed == 1
        assert harness.execute(UndoGroupCommand(group_id=deleted.group_id), harness.OWNER).is_success
        after = {t: rows for t, rows in harness.snapshot(BOOKKEEPING).items() if t in ("movements", "links", "items")}
        assert after == before

    def test_undo_twice_is_refused(self, harness):
        group = harness.register(harness.OWNER).value.group_id
        assert harness.execute(UndoGroupCommand(group_id=group), harness.OWNER).is_success
        assert harness.execute(UndoGroupCommand(group_id=group), harness.OWNER).error_details.code == "already_undone"

    def test_undo_registration_retires_the_movement(self, harness):
        created = harness.register(harness.OWNER).value
        harness.execute(UndoGroupCommand(group_id=created.group_id), harness.OWNER)
        assert harness.get("movements", created.created_ids[0]).lifecycle is Lifecycle.DELETED

    def test_revert_preview_writes_nothing_then_revert_applies(self, harness):
        movement = harness.register(harness.OWNER, 1500).value.created_ids[0]
        for amount in (1600, 1700):
            harness.execute(EditFieldsCommand(record_type="movement", record_id=movement,
                                              changes={"amount_minor": amount}), harness.OWNER)
        before = harness.snapshot()
        preview = harness.execute(RevertRecordCommand(record_type="movement", record_id=movement, to_version=1,
                                                      preview=True), harness.OWNER).value
        assert preview.status.value == "preview" and preview.changes[0]["after"]["amount_minor"] == 1500
        assert harness.snapshot() == before
        harness.execute(RevertRecordCommand(record_type="movement", record_id=movement, to_version=1), harness.OWNER)
        assert harness.get("movements", movement).amount_minor == 1500

    def test_later_change_needs_owner_confirmation(self, harness):
        movement = harness.register(harness.OWNER, 1500).value.created_ids[0]
        group = harness.execute(EditFieldsCommand(record_type="movement", record_id=movement,
                                                  changes={"amount_minor": 1800}), harness.OWNER).value.group_id
        harness.execute(EditFieldsCommand(record_type="movement", record_id=movement, changes={"note": "later"}),
                        harness.OWNER)
        assert harness.execute(UndoGroupCommand(group_id=group), harness.OWNER).error_details.code == "undo_conflicts"
        assert harness.execute(UndoGroupCommand(group_id=group, confirm_overwrite=True), harness.OWNER).is_success
        restored = harness.get("movements", movement)
        assert (restored.amount_minor, restored.note) == (1500, "later")

    def test_purged_history_fails_whole(self, harness):
        movement = harness.register(harness.OWNER, 1500).value.created_ids[0]
        group = harness.execute(EditFieldsCommand(record_type="movement", record_id=movement,
                                                  changes={"amount_minor": 1800}), harness.OWNER).value.group_id

        async def purge():
            async with harness.container.unit_of_work_factory.begin() as uow:
                found = await uow.audit.find(Filter.where(operation_group_id=group))
                entries = [e.id for e in found.value]
                await uow.audit.redact(entries)
                await uow.commit()
        harness.sync(purge())
        before = harness.snapshot()
        assert harness.execute(UndoGroupCommand(group_id=group), harness.OWNER).error_details.code == "OPS-3"
        assert harness.snapshot() == before

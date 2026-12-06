"""INV-6, FR-CLS-6 (brief: tests to propose): changing or deleting a hint changes no record."""
from app.application.operations.commands.classification import (
    Classification,
    ClassifyCommand,
    DeleteHintCommand,
    UpdateHintCommand,
)
from app.application.operations.commands.undo import UndoGroupCommand

RECORDS = ("movements", "items", "item_tags", "movement_tags", "links", "evidence", "accounts", "categories")


def _records(harness) -> dict:  # type: ignore[no-untyped-def]
    codec = harness.container.codec
    return {t: sorted(str(codec.to_dict(r)) for r in harness.rows(t)) for t in RECORDS}


def test_update_delete_merchant_hint_and_undo_leave_records_identical(harness) -> None:  # type: ignore[no-untyped-def]
    harness.seed_catalog()
    groceries, cleaning, home = (harness.category_id(n) for n in ("Groceries", "Cleaning", "Furniture and household"))
    movement = harness.receipt(harness.OWNER, ["LECHE ENTERA 1L", "LEJIA 2L"]).value.created_ids[0]
    milk = harness.items_of(movement)[0]
    assert harness.execute(ClassifyCommand(classifications=[Classification(
        record_type="item", record_id=milk.id, category_id=groceries)]), harness.OWNER).is_success
    hint = next(h for h in harness.rows("hints") if h.key_norm == "leche entera 1l")
    before = _records(harness)

    changed = harness.execute(UpdateHintCommand(hint_id=hint.id, category_id=cleaning), harness.OWNER)
    assert changed.is_success and harness.get("hints", hint.id).category_id == cleaning
    shop = harness.execute(UpdateHintCommand(merchant="Mercadona", category_id=home), harness.OWNER)
    assert shop.is_success
    deleted = harness.execute(DeleteHintCommand(hint_id=hint.id), harness.OWNER)
    assert deleted.is_success
    assert harness.execute(UndoGroupCommand(group_id=deleted.value.group_id), harness.OWNER).is_success

    assert _records(harness) == before
    assert harness.get("items", milk.id).category_id == groceries

"""FR-CLS-3: once a movement has products, they carry the categories; the movement-level one is cleared."""
from app.application.operations.commands.classification import Classification, ClassifyCommand
from app.application.operations.commands.movements import AttachEvidenceCommand, NewItem, NewMovement
from app.domain.models.enums import MovementType, ValueStatus

from tests.conftest import TODAY

C = ValueStatus.CONFIRMED


def test_products_arriving_clear_the_movement_category(harness) -> None:  # type: ignore[no-untyped-def]
    harness.seed_catalog()
    movement = harness.register(harness.OWNER, amount=200, merchant="Mercadona", merchant_status=C).value.created_ids[0]
    assert harness.execute(ClassifyCommand(classifications=[Classification(
        record_type="movement", record_id=movement, category_id=harness.category_id("Groceries"))]),
        harness.OWNER).is_success
    assert harness.get("movements", movement).category_id is not None

    incoming = NewMovement(type=MovementType.EXPENSE, date=TODAY, date_status=C, amount_minor=200, amount_status=C,
                           merchant="Mercadona", merchant_status=C,
                           items=[NewItem(original_text=t, line_total_minor=100, line_total_status=C)
                                  for t in ("PAN BARRA", "LEJIA 2L")])
    attached = harness.execute(AttachEvidenceCommand(movement_id=movement, incoming=incoming), harness.OWNER)
    assert attached.is_success

    assert harness.get("movements", movement).category_id is None
    assert len(harness.items_of(movement)) == 2


def test_a_movement_with_products_refuses_a_movement_category(harness) -> None:  # type: ignore[no-untyped-def]
    harness.seed_catalog()
    movement = harness.receipt(harness.OWNER, ["PAN BARRA"]).value.created_ids[0]
    before = harness.snapshot()
    result = harness.execute(ClassifyCommand(classifications=[Classification(
        record_type="movement", record_id=movement, category_id=harness.category_id("Groceries"))]), harness.OWNER)
    assert not result.is_success and result.error_details.code == "classify_items"
    assert harness.snapshot() == before

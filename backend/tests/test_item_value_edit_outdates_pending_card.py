"""FR-DSH-5, AC-11, DL-124: a "values could not be read" card is outdated when one of its unread product values is
given in the dashboard, lists only the values still unread, and closes once none is left; another change to those
lines (a category) leaves it alone."""
from __future__ import annotations

from app.application.dashboard.dashboard_writes import ItemForm
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.commands.movements import NewEvidence, NewItem
from app.domain.models.enums import EvidenceKind, ReviewKind, ReviewStatus, ValueStatus
from tests.conftest import Harness


def test_item_value_edit_outdates_pending_card(harness: Harness) -> None:
    harness.seed_catalog()
    assert harness.execute(UpdateSettingsCommand(home_currency="EUR"), harness.OWNER).is_success
    items = [NewItem(original_text="LECHE", line_total_minor=95, line_total_status=ValueStatus.CONFIRMED),
             NewItem(original_text="HUEVOS", line_total_minor=None, line_total_status=ValueStatus.PENDING),
             NewItem(original_text="YOGUR", line_total_minor=None, line_total_status=ValueStatus.PENDING)]
    photo = harness.seed_document()
    evidence = [NewEvidence(document_id=photo, kind=EvidenceKind.PHOTO, field="line_total", item_position=p, source_text=t)
                for p, t in ((2, "HUEVOS ?,??"), (3, "YOGUR ?,??"))]
    assert harness.register(harness.OWNER, 300, merchant="MERCADONA", merchant_status=ValueStatus.CONFIRMED,
                            items=items, evidence=evidence).is_success
    [card] = [r for r in harness.rows("review_items") if r.kind is ReviewKind.PENDING_FIELD]
    eggs, yogurt = (next(i for i in harness.rows("items") if i.original_text == t) for t in ("HUEVOS", "YOGUR"))
    writes = harness.container.dashboard_writes

    def edit(item_id: str, form: ItemForm) -> None:
        assert harness.sync(writes.edit_item(item_id, form)).is_success

    def now() -> object:
        return harness.get("review_items", card.id)

    edit(eggs.id, ItemForm(category_id=harness.category_id("Groceries")))
    assert now().card_version == card.card_version, "a category change is not the unread value"

    edit(eggs.id, ItemForm(line_total="2,10"))
    after = now()
    assert (after.card_version, after.status) == (card.card_version + 1, ReviewStatus.OPEN)
    assert [f["item_id"] for f in after.subject_json["fields"]] == [yogurt.id]

    edit(yogurt.id, ItemForm(line_total="1,00"))
    closed = now()
    assert closed.status is ReviewStatus.RESOLVED and closed.card_version == card.card_version + 2
    assert closed.resolution_json == {"decision": "values_given", "decided_by": "user"}

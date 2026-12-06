"""INV-7 / VAL-5: only active categories of the right kind are assigned, by the owner or the agent."""
import pytest

from app.application.operations.commands.catalog import SetCategoryActiveCommand
from app.application.operations.commands.classification import Classification, ClassifyCommand
from app.domain.models.enums import Mode, ValueSource


def _classify(harness, ctx, item_id, category_id=None, tag_ids=None):  # type: ignore[no-untyped-def]
    source = ValueSource.AGENT_JUDGMENT if ctx is harness.AGENT else ValueSource.USER_CONFIRMED
    return harness.execute(ClassifyCommand(classifications=[Classification(
        record_type="item", record_id=item_id, category_id=category_id, tag_ids=tag_ids, source=source)]), ctx)


@pytest.mark.parametrize("actor", ["owner", "agent"])
def test_unknown_inactive_and_wrong_kind_are_refused(harness, actor) -> None:  # type: ignore[no-untyped-def]
    harness.seed_catalog()
    harness.set_mode(Mode.AUTOMATIC)
    ctx = harness.OWNER if actor == "owner" else harness.AGENT
    item = harness.items_of(harness.receipt(harness.OWNER, ["PAN BARRA"]).value.created_ids[0])[0]
    assert harness.execute(SetCategoryActiveCommand(category_id=harness.category_id("Food"), active=False),
                           harness.OWNER).is_success   # cascades to Groceries (DL-79)
    before = harness.snapshot()

    for kwargs in ({"category_id": "made-up"}, {"category_id": harness.category_id("Groceries")},
                   {"category_id": harness.category_id("work")},          # a tag is not a category
                   {"tag_ids": [harness.category_id("Transport")]}):      # a category is not a tag
        result = _classify(harness, ctx, item.id, **kwargs)
        assert not result.is_success and result.error_details.details["rule"] == "VAL-5", kwargs

    assert harness.snapshot() == before
    assert _classify(harness, ctx, item.id, category_id=harness.category_id("Transport")).is_success

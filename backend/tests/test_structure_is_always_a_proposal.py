"""operations.md §2, rule 3: categories, hints and equivalence groups from the agent are always a card, even in
Automatic; nothing is written until the owner approves."""
import pytest

from app.application.operations.commands.catalog import CreateCategoryCommand
from app.application.operations.commands.classification import (
    CreateEquivalenceGroupCommand,
    DeleteEquivalenceGroupCommand,
    DeleteHintCommand,
    UpdateHintCommand,
)
from app.application.operations.commands.review import ResolveReviewCommand
from app.domain.models.enums import Lifecycle, Mode, ReviewKind


def _approve(harness, review_item_id):  # type: ignore[no-untyped-def]
    item = harness.get("review_items", review_item_id)
    return harness.execute(ResolveReviewCommand(review_item_id=item.id, card_version=item.card_version, option_id="approve"),
                           harness.OWNER)


@pytest.mark.parametrize("mode", [Mode.PILOT, Mode.AUTOMATIC])
def test_agent_structure_becomes_a_card(harness, mode) -> None:  # type: ignore[no-untyped-def]
    harness.seed_catalog()
    harness.set_mode(mode)
    home = harness.category_id("Furniture and household")
    commands = [(CreateCategoryCommand(category_name="Pets"), ReviewKind.CATEGORY_PROPOSAL),
                (UpdateHintCommand(merchant="Amazon", category_id=home), ReviewKind.PROPOSED_CHANGE),
                (CreateEquivalenceGroupCommand(group_name="Milk", item_texts=["LECHE ENTERA 1L", "LECHE SEMI 1L"]),
                 ReviewKind.EQUIVALENCE_PROPOSAL)]
    for command, kind in commands:
        before = {t: len(r) for t, r in harness.snapshot().items()}
        before_structure = (len(harness.rows("hints")), len(harness.rows("equivalences")))
        result = harness.execute(command, harness.AGENT)
        assert result.is_success and result.value.status.value == "proposed", command
        assert harness.get("review_items", result.value.review_item_ids[0]).kind is kind
        after = {t: len(r) for t, r in harness.snapshot().items()}
        assert after["categories"] == before["categories"]
        assert (len(harness.rows("hints")), len(harness.rows("equivalences"))) == before_structure


def test_equivalence_group_exists_only_after_approval_and_is_reversible(harness) -> None:  # type: ignore[no-untyped-def]
    harness.set_mode(Mode.AUTOMATIC)
    proposed = harness.execute(CreateEquivalenceGroupCommand(
        group_name="Milk", item_texts=["LECHE ENTERA 1L", "leche  entera 1l", "LECHE SEMI 1L"]), harness.AGENT)
    assert harness.rows("equivalences") == []
    assert _approve(harness, proposed.value.review_item_ids[0]).is_success
    group = harness.rows("equivalences")[0]
    assert sorted(m.item_text_norm for m in harness.rows("equivalence_members")) == ["leche entera 1l", "leche semi 1l"]

    removal = harness.execute(DeleteEquivalenceGroupCommand(equivalence_group_id=group.id), harness.AGENT)
    assert removal.value.status.value == "proposed"
    assert harness.get("equivalences", group.id).lifecycle is Lifecycle.ACTIVE
    assert _approve(harness, removal.value.review_item_ids[0]).is_success
    assert harness.get("equivalences", group.id).lifecycle is Lifecycle.DELETED


def test_agent_hint_deletion_is_a_card_too(harness) -> None:  # type: ignore[no-untyped-def]
    harness.seed_catalog()
    assert harness.execute(UpdateHintCommand(merchant="Amazon", category_id=harness.category_id("Furniture and household")),
                           harness.OWNER).is_success
    harness.set_mode(Mode.AUTOMATIC)
    hint = harness.rows("hints")[0]
    result = harness.execute(DeleteHintCommand(hint_id=hint.id), harness.AGENT)
    assert result.value.status.value == "proposed"
    assert harness.get("hints", hint.id).lifecycle is Lifecycle.ACTIVE

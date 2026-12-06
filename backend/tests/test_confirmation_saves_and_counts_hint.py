"""FR-CLS-4, FR-CLS-8: the owner's confirmations save and count hints; the assistant's own judgment saves none."""
from app.application.operations.commands.classification import Classification, ClassifyCommand
from app.domain.models.enums import Mode, ValueSource, ValueStatus


def _classify(harness, ctx, item_id, category_id, source=ValueSource.USER_CONFIRMED):  # type: ignore[no-untyped-def]
    result = harness.execute(ClassifyCommand(classifications=[Classification(
        record_type="item", record_id=item_id, category_id=category_id, source=source)]), ctx)
    assert result.is_success
    return result


def _hint(harness, text):  # type: ignore[no-untyped-def]
    return next((h for h in harness.rows("hints") if h.key_norm == text), None)


def test_same_category_counts_and_a_change_replaces(harness) -> None:  # type: ignore[no-untyped-def]
    harness.seed_catalog()
    groceries, pharmacy = harness.category_id("Groceries"), harness.category_id("Pharmacy")
    first = harness.items_of(harness.receipt(harness.OWNER, ["IBUPROFENO 600"]).value.created_ids[0])[0]
    second = harness.items_of(harness.receipt(harness.OWNER, [" ibuprofeno  600"], merchant="Dia").value.created_ids[0])[0]

    _classify(harness, harness.OWNER, first.id, groceries)
    assert (_hint(harness, "ibuprofeno 600").category_id, _hint(harness, "ibuprofeno 600").confirmations) == (groceries, 1)
    _classify(harness, harness.OWNER, second.id, groceries)
    assert _hint(harness, "ibuprofeno 600").confirmations == 2
    _classify(harness, harness.OWNER, second.id, pharmacy)
    hint = _hint(harness, "ibuprofeno 600")
    assert (hint.category_id, hint.confirmations) == (pharmacy, 1)
    assert len(harness.rows("hints")) == 1

    item = harness.get("items", second.id)
    assert (item.category_source, item.category_status) == (ValueSource.USER_CONFIRMED, ValueStatus.USER_PROVIDED)


def test_agent_judgment_saves_no_hint_but_relayed_owner_words_do(harness) -> None:  # type: ignore[no-untyped-def]
    harness.seed_catalog()
    harness.set_mode(Mode.AUTOMATIC)
    groceries = harness.category_id("Groceries")
    bread, milk = harness.items_of(harness.receipt(harness.OWNER, ["PAN BARRA", "LECHE SEMI 1L"]).value.created_ids[0])

    _classify(harness, harness.AGENT, bread.id, groceries, ValueSource.AGENT_JUDGMENT)
    assert harness.rows("hints") == []
    item = harness.get("items", bread.id)
    assert (item.category_source, item.category_status) == (ValueSource.AGENT_JUDGMENT, ValueStatus.CONFIRMED)

    _classify(harness, harness.AGENT, milk.id, groceries, ValueSource.USER_STATED)
    assert _hint(harness, "leche semi 1l").confirmations == 1
    assert harness.get("items", milk.id).category_status is ValueStatus.USER_PROVIDED

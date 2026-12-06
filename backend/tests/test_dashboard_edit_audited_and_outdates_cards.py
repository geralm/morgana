"""AC-11, FR-DSH-2, FR-DSH-5: an amount edited in the dashboard is validated, written through the operations layer as
`user_dashboard` with trigger `dashboard`, and the open card about that movement gets a new version, announced with
`card_outdated`, while it stays open for the value still unread."""
from __future__ import annotations

from typing import Any

from app.application.dashboard.dashboard_writes import MovementForm
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.commands.movements import NewEvidence
from app.domain.models.enums import Actor, AuditAction, EvidenceKind, ReviewKind, ReviewStatus, TriggerType, ValueStatus
from app.domain.models.events import EventType
from tests.conftest import Harness


def test_dashboard_edit_audited_and_outdates_cards(harness: Harness) -> None:
    assert harness.execute(UpdateSettingsCommand(home_currency="EUR"), harness.OWNER).is_success
    photo = harness.seed_document()
    evidence = [NewEvidence(document_id=photo, kind=EvidenceKind.PHOTO, field=f, source_text=t)
                for f, t in (("total", "TOTAL ??,??"), ("merchant", "M?R??D?"))]
    assert harness.register(harness.OWNER, None, merchant=None, merchant_status=ValueStatus.PENDING,
                            evidence=evidence).is_success
    [movement] = harness.rows("movements")
    [card] = [r for r in harness.rows("review_items") if r.kind is ReviewKind.PENDING_FIELD]
    published: list[Any] = []
    bus = harness.container.event_bus
    original = bus.publish

    async def record(event: Any) -> Any:
        published.append(event)
        return await original(event)

    bus.publish = record  # type: ignore[method-assign]
    writes = harness.container.dashboard_writes

    before = harness.snapshot()
    refused = harness.sync(writes.edit(movement.id, MovementForm(amount="abc")))
    assert not refused.is_success and harness.snapshot() == before, "validated: nothing is written"

    assert harness.sync(writes.edit(movement.id, MovementForm(amount="21,10"))).is_success

    edited = harness.get("movements", movement.id)
    assert (edited.amount_minor, edited.amount_status) == (2110, ValueStatus.USER_PROVIDED)
    [entry] = [e for e in harness.rows("audit")
               if e.record_id == movement.id and e.action is AuditAction.UPDATE]
    assert (entry.actor, entry.trigger_type) == (Actor.USER_DASHBOARD, TriggerType.DASHBOARD)
    now = harness.get("review_items", card.id)
    assert (now.card_version, now.status) == (card.card_version + 1, ReviewStatus.OPEN)
    assert [f["field"] for f in now.subject_json["fields"]] == ["merchant"]
    assert any(e.type is EventType.CARD_OUTDATED and e.data == {"card_id": card.id, "current_version": now.card_version}
               for e in published)

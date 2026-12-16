"""An exact-match attach fills only empty or pending values and reports differences (FR-DUP-3, DL-69, DL-72)."""
from __future__ import annotations

from conftest import TODAY

from app.application.operations.commands.movements import AttachEvidenceCommand, NewMovement
from app.domain.models.enums import MovementType, ValueStatus


def test_attach_fills_pending_and_keeps_owner_values(harness):
    existing = harness.register(harness.OWNER, None, merchant="Bar Sol", merchant_status=ValueStatus.USER_PROVIDED).value.created_ids[0]
    incoming = NewMovement(type=MovementType.EXPENSE, date=TODAY, date_status=ValueStatus.CONFIRMED,
                           amount_minor=1200, amount_status=ValueStatus.CONFIRMED,
                           merchant="BAR SOL CENTRO", merchant_status=ValueStatus.CONFIRMED)
    result = harness.execute(AttachEvidenceCommand(movement_id=existing, incoming=incoming), harness.OWNER)

    assert result.is_success
    movement = harness.get("movements", existing)
    assert (movement.amount_minor, movement.amount_status) == (1200, ValueStatus.CONFIRMED)
    assert (movement.merchant, movement.merchant_status) == ("Bar Sol", ValueStatus.USER_PROVIDED)
    assert len(harness.rows("movements")) == 1
    assert "merchant" in str(result.value.details)

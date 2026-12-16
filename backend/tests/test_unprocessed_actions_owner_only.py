"""Rule 3, rule 6, FR-ERR-2, DL-92: only the owner dismisses an unprocessed item or marks it entered by hand; the
assistant is refused; an item already closed is refused (`not_open`); both choices are audited and undoable."""
from __future__ import annotations

from app.application.operations.commands.intake import (
    DismissUnprocessedCommand,
    RecordDocumentCommand,
    RecordUnprocessedCommand,
    ResolveUnprocessedCommand,
)
from app.application.operations.commands.undo import UndoGroupCommand
from app.application.operations.context import Context
from app.domain.models.enums import Actor, TriggerType, UnprocessedStatus
from tests.conftest import Harness

SYSTEM = Context(Actor.SYSTEM, TriggerType.MESSAGE, "m1")
DASHBOARD = Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD, "screen")


def _item(harness: Harness) -> str:
    recorded = harness.execute(RecordDocumentCommand(message_id="m1", text="a statement"), SYSTEM)
    assert recorded.is_success
    [document] = harness.rows("documents")
    assert harness.execute(RecordUnprocessedCommand(document_id=document.id, part="whole", reason_code="statement_not_supported",
                                                    reason_text="Statements are not supported yet."), SYSTEM).is_success
    [item] = [i for i in harness.rows("unprocessed") if i.status is UnprocessedStatus.OPEN]
    return item.id


def test_unprocessed_actions_owner_only(harness: Harness) -> None:
    item = _item(harness)
    for command in (DismissUnprocessedCommand(unprocessed_id=item), ResolveUnprocessedCommand(unprocessed_id=item)):
        refused = harness.execute(command, harness.AGENT)
        assert not refused.is_success and refused.error_details.code == "mode_forbidden"
    assert harness.get("unprocessed", item).status is UnprocessedStatus.OPEN

    dismissed = harness.execute(DismissUnprocessedCommand(unprocessed_id=item), DASHBOARD)
    assert dismissed.is_success and harness.get("unprocessed", item).status is UnprocessedStatus.DISMISSED
    again = harness.execute(ResolveUnprocessedCommand(unprocessed_id=item), harness.OWNER)
    assert not again.is_success and again.error_details.code == "not_open"
    assert any(a.record_id == item for a in harness.rows("audit"))

    assert harness.execute(UndoGroupCommand(group_id=dismissed.value.group_id), DASHBOARD).is_success
    assert harness.get("unprocessed", item).status is UnprocessedStatus.OPEN
    assert harness.execute(ResolveUnprocessedCommand(unprocessed_id=item), harness.OWNER).is_success
    assert harness.get("unprocessed", item).status is UnprocessedStatus.RESOLVED_MANUALLY

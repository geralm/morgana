"""Rule 3 / NFR-1, FR-MOD-1: what each actor may write in each mode."""
from app.application.operations.commands.catalog import (
    CreateAccountCommand,
    CreateCategoryCommand,
    InitializeInstanceCommand,
)
from app.application.operations.context import Context
from app.domain.models.enums import AccountKind, Actor, Mode, ReviewKind, TriggerType


class TestModeAuthorization:
    def test_planning_rejects_agent_writes_and_writes_nothing(self, harness):
        harness.set_mode(Mode.PLANNING)
        before = harness.snapshot()
        result = harness.register(harness.AGENT)
        assert not result.is_success and result.error_details.code == "mode_forbidden"
        assert harness.snapshot() == before

    def test_pilot_turns_agent_write_into_proposed_change_only(self, harness):
        before = {t: len(rows) for t, rows in harness.snapshot().items()}
        result = harness.register(harness.AGENT)
        after = {t: len(rows) for t, rows in harness.snapshot().items()}
        assert result.value.status.value == "proposed"
        item = harness.get("review_items", result.value.review_item_ids[0])
        assert item.kind is ReviewKind.PROPOSED_CHANGE
        grown = {t for t in after if after[t] != before[t]}
        assert grown == {"review_items", "audit", "operation_groups"}
        assert after["movements"] == before["movements"]

    def test_pilot_validates_before_proposing(self, harness):
        result = harness.register(harness.AGENT, amount=0)
        assert not result.is_success and result.error_details.details["rule"] == "VAL-1"

    def test_automatic_commits_agent_writes(self, harness):
        harness.set_mode(Mode.AUTOMATIC)
        result = harness.register(harness.AGENT)
        assert result.value.status.value == "committed"
        entry = [e for e in harness.rows("audit") if e.record_id == result.value.created_ids[0]][0]
        assert (entry.actor, entry.mode, entry.trigger_id) == (Actor.AGENT, Mode.AUTOMATIC, "agent-message")

    def test_agent_structure_changes_are_proposals_in_every_mode(self, harness):
        harness.set_mode(Mode.AUTOMATIC)
        account = harness.execute(CreateAccountCommand(account_name="Card", kind=AccountKind.CARD), harness.AGENT)
        category = harness.execute(CreateCategoryCommand(category_name="Pets"), harness.AGENT)
        assert account.value.status.value == "proposed" and category.value.status.value == "proposed"
        assert [a.name for a in harness.rows("accounts")] == ["Main"]

    def test_owner_writes_commit_in_every_mode(self, harness):
        for n, mode in enumerate((Mode.PILOT, Mode.PLANNING, Mode.AUTOMATIC), start=1):
            harness.set_mode(mode)
            # distinct purchases: equal ones would be matched (FR-DUP-3)
            assert harness.register(harness.OWNER, amount=1000 * n).value.status.value == "committed"

    def test_only_the_system_initializes(self, harness):
        assert harness.execute(InitializeInstanceCommand(), harness.OWNER).error_details.code == "mode_forbidden"
        system = Context(Actor.SYSTEM, TriggerType.SYSTEM)
        assert harness.execute(InitializeInstanceCommand(), system).value.status.value == "no_change"   # idempotent

"""DL-152, FR-DEL-2: the account purge deletes only for the owner acting in the app, with the word typed exactly,
on a confirmation that is current (the last one prepared, within 10 minutes), and never while the assistant is
working. Every refusal leaves the data in place. Real operations, store and purge; the agent context is the one
every agent tool uses."""
from __future__ import annotations

from datetime import timedelta

from app.application.operations.context import Context
from app.domain.models.enums import Actor, TriggerType
from tests.conftest import Harness

OWNER_IN_APP = Context(Actor.USER_DASHBOARD, TriggerType.DASHBOARD, "purge")


def _refused(harness: Harness, purge_id: str, word: str, ctx: Context, code: str) -> None:
    result = harness.sync(harness.container.account_purge.confirm(purge_id, word, ctx))
    assert not result.is_success and result.error_details.code == code
    assert harness.container.instance_store.is_open() and len(harness.rows("movements")) == 1


def test_account_purge_needs_owner_word_and_fresh_confirmation(harness: Harness, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    assert harness.register(harness.OWNER).is_success
    purge = harness.container.account_purge
    first = harness.sync(purge.prepare()).value

    for actor in (Actor.AGENT, Actor.PLAN_EXECUTOR, Actor.USER_CHAT, Actor.SYSTEM):
        _refused(harness, first.id, "DELETE", Context(actor, TriggerType.MESSAGE, "m"), "owner_only")
    for word in ("", "delete", "DELET", "DELETE ALL"):
        _refused(harness, first.id, word, OWNER_IN_APP, "confirmation_mismatch")
    _refused(harness, "not-an-id", "DELETE", OWNER_IN_APP, "purge_expired")

    second = harness.sync(purge.prepare()).value                     # a newer confirmation replaces the first
    _refused(harness, first.id, "DELETE", OWNER_IN_APP, "purge_expired")

    monkeypatch.setattr(purge, "_busy", lambda: True)                # the assistant is answering
    _refused(harness, second.id, "DELETE", OWNER_IN_APP, "busy")
    monkeypatch.setattr(purge, "_busy", lambda: False)

    clock = harness.container.clock
    clock.set(clock.now() + timedelta(minutes=11))                   # past the 10 minutes
    _refused(harness, second.id, "DELETE", OWNER_IN_APP, "purge_expired")

    third = harness.sync(purge.prepare()).value
    assert harness.sync(purge.confirm(third.id, " BORRAR ", OWNER_IN_APP)).is_success   # the Spanish word works too
    assert not harness.container.instance_store.is_open()

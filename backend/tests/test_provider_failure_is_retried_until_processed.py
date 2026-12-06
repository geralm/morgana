"""DL-139–141, FR-ERR-2: an input the AI provider did not answer is retried in the background after 1, 5 and 15
minutes, then hourly, quietly (nothing posted while it still fails); when the provider answers, it is processed and
no longer waits. After 24 hours of failures the assistant says once that it could not be processed, retries stop
and the item stays open for the owner. Real store, worker and handlers; the turn is a stand-in that, like the chat
turn runner, keeps the message again while the provider is down."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.application.conversation.message_service import AcceptedMessage
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.ingestion.document_files import DocumentFiles
from app.application.unprocessed.provider_retry_worker import ProviderRetryWorker
from app.domain.models.enums import UnprocessedStatus
from app.domain.rules.retry_schedule import RetrySchedule
from tests.conftest import Harness


class StandInTurn:
    """The provider is down until `up` is set: a retry then keeps the message again, as the runner does (DL-140)."""

    def __init__(self, harness: Harness) -> None:
        self.harness = harness
        self.up = False
        self.calls: list[AcceptedMessage] = []

    async def __call__(self, accepted: AcceptedMessage) -> None:
        self.calls.append(accepted)
        if not self.up:
            assert accepted.document_id is not None
            await self.harness.container.chat_turns._unanswered.keep(accepted.document_id, accepted.message_id)


def _setup(harness: Harness) -> tuple[ProviderRetryWorker, StandInTurn, AcceptedMessage]:
    c = harness.container
    assert harness.execute(UpdateSettingsCommand(home_currency="EUR", timezone="Europe/Madrid"), harness.OWNER).is_success
    accepted = harness.sync(c.messages.accept_text("lunch 12 euros yesterday")).value
    assert harness.sync(c.chat_turns._unanswered.keep(accepted.document_id, accepted.message_id))   # first failure
    turn = StandInTurn(harness)
    worker = ProviderRetryWorker(c.unit_of_work_factory, c.operations, DocumentFiles(c.unit_of_work_factory, c.storage),
                                 c.conversation, c.event_bus, c.clock, c.id_generator, turn, lambda: True)
    return worker, turn, accepted


def _waiting(harness: Harness) -> list[Any]:
    return [i for i in harness.rows("unprocessed")
            if i.reason_code == RetrySchedule.CODE and i.status is UnprocessedStatus.OPEN]


def _posted(harness: Harness) -> int:
    return len(harness.sync(harness.container.conversation.recent(100)).value)


def test_provider_failure_is_retried_until_processed(harness: Harness) -> None:
    worker, turn, accepted = _setup(harness)
    start = harness.container.clock.now()
    [item] = _waiting(harness)
    assert (item.attempts, item.next_retry_at) == (1, start + timedelta(minutes=1))
    posted = _posted(harness)

    harness.container.clock.set(start + timedelta(seconds=30))
    assert harness.sync(worker.run_due()) == 0   # not due yet

    harness.container.clock.set(start + timedelta(minutes=1))
    assert harness.sync(worker.run_due()) == 1   # tried, provider still down
    [item] = _waiting(harness)
    assert (item.attempts, item.next_retry_at) == (2, start + timedelta(minutes=6))
    assert _posted(harness) == posted            # quiet: nothing said while it fails

    turn.up = True
    harness.container.clock.set(start + timedelta(minutes=6))
    assert harness.sync(worker.run_due()) == 1
    assert _waiting(harness) == []               # answered: no longer waiting
    last = turn.calls[-1]
    assert (last.message_id, last.document_id, last.text) == (accepted.message_id, accepted.document_id, accepted.text)

    harness.container.clock.set(start + timedelta(hours=2))
    assert harness.sync(worker.run_due()) == 0


def test_after_24_hours_one_message_and_retries_stop(harness: Harness) -> None:
    worker, turn, _ = _setup(harness)
    start = harness.container.clock.now()
    posted = _posted(harness)
    tries = []
    while True:
        [item] = _waiting(harness)
        if item.next_retry_at is None or item.next_retry_at - start >= timedelta(hours=24):
            break
        tries.append(item.next_retry_at - start)
        harness.container.clock.set(item.next_retry_at)
        harness.sync(worker.run_due())
    assert tries[:5] == [timedelta(minutes=m) for m in (1, 6, 21, 81, 141)]   # +1, +5, +15, then hourly
    assert _posted(harness) == posted

    [item] = _waiting(harness)   # the first try due after the 24 hours ends it
    assert timedelta(hours=24) <= item.next_retry_at - start < timedelta(hours=25)
    harness.container.clock.set(item.next_retry_at)
    assert harness.sync(worker.run_due()) == 1
    [item] = _waiting(harness)
    assert item.next_retry_at is None and item.status is UnprocessedStatus.OPEN   # left for Retry or Dismiss
    assert _posted(harness) == posted + 1
    said = [m.content for m in harness.sync(harness.container.conversation.recent(100)).value]
    assert sum("could not be answered" in t for t in said) == 1

    harness.container.clock.set(start + timedelta(hours=30))
    assert harness.sync(worker.run_due()) == 0
    assert _posted(harness) == posted + 1

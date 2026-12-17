"""DL-140, FR-ERR-2: when the provider does not answer a typed message and the turn saved nothing, the message is kept
to be answered automatically and the reply says so. A turn that already saved something is not kept (running it
again could register it twice), and neither is a failure that trying later cannot fix (a refused key). Real chat turn
runner and store; the assistant is a stand-in that fails."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import pytest

from app.agents.tools.turn_context import TurnContext
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.operations.commands.movements import NewMovement, RegisterMovementsCommand
from app.application.operations.context import Context
from app.application.unprocessed.unanswered_messages import UnansweredMessages
from app.domain.models.enums import Actor, MovementType, TriggerType, UnprocessedStatus, ValueStatus
from app.domain.rules.retry_schedule import RetrySchedule
from app.shared.result import ErrorDetail, ErrorType, Result
from tests.conftest import TODAY, Harness


def _answer(harness: Harness, monkeypatch: pytest.MonkeyPatch, retryable: bool, saves: bool) -> tuple[Any, str]:
    async def failing_assistant(turn: TurnContext, history: Any, on_token: Any, on_activity: Any = None) -> Result[Any, ErrorDetail]:
        if saves:   # the agent registered something before the provider stopped answering
            done = await harness.container.operations.execute(*_movement(turn.message_id))
            assert done.is_success
        return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
            "provider_failure", "The AI provider did not answer.", {"retryable": retryable}))
    assert harness.execute(UpdateSettingsCommand(home_currency="EUR", timezone="Europe/Madrid"), harness.OWNER).is_success
    monkeypatch.setattr(harness.container.assistant, "run", failing_assistant)
    accepted = harness.sync(harness.container.messages.accept_text("lunch 12 euros yesterday")).value

    async def turn() -> None:
        harness.container.chat_turns.start(accepted)
        await harness.container.chat_turns.wait_idle()
    asyncio.run(turn())
    reply = next(m for m in harness.sync(harness.container.conversation.recent(10)).value if m.id == accepted.reply_id)
    return accepted, reply.content


def _movement(message_id: str) -> tuple[RegisterMovementsCommand, Context]:
    movement = NewMovement(type=MovementType.EXPENSE, date=TODAY, date_status=ValueStatus.CONFIRMED,
                           amount_minor=1200, amount_status=ValueStatus.CONFIRMED)
    return RegisterMovementsCommand(movements=[movement]), Context(Actor.USER_CHAT, TriggerType.MESSAGE, message_id)


def _kept(harness: Harness) -> list[Any]:
    return [i for i in harness.rows("unprocessed") if i.reason_code == RetrySchedule.CODE]


def test_failed_turn_without_writes_is_kept(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    accepted, reply = _answer(harness, monkeypatch, retryable=True, saves=False)
    [item] = _kept(harness)
    assert item.document_id == accepted.document_id and item.status is UnprocessedStatus.OPEN
    assert (item.attempts, item.next_retry_at) == (1, harness.container.clock.now() + timedelta(minutes=1))
    assert UnansweredMessages.REPLY in reply


def test_turn_that_saved_something_is_not_kept(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    _, reply = _answer(harness, monkeypatch, retryable=True, saves=True)
    assert _kept(harness) == []
    assert len(harness.rows("movements")) == 1          # registered once, not to be run again
    assert UnansweredMessages.REPLY not in reply


def test_failure_retrying_cannot_fix_is_not_kept(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    _, reply = _answer(harness, monkeypatch, retryable=False, saves=False)
    assert _kept(harness) == []
    assert UnansweredMessages.REPLY not in reply

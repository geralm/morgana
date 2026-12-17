"""DL-178, AD-21: each chat reply records how it went (outcome, steps, time, tokens of the provider calls made during
the turn) and nothing of what was said: no text, amounts or card digits."""
from __future__ import annotations

import asyncio
import dataclasses
from pathlib import Path
from typing import Any

from app.agents.assistant.assistant_graph import TurnOutcome
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.domain.models.enums import Capability
from app.domain.models.usage import UsageRecord
from app.shared.result import Result
from tests.conftest import Harness

QUESTION = "how much did I pay with card 4111 1111 1111 1234 at Mercadona? it was 42,10"
REPLY = "You paid 42,10 € at Mercadona."


class TalkingAssistant:
    """Looks something up, makes one provider call (as the real model would record it), then answers."""

    def __init__(self, container: Any) -> None:
        self.container = container

    async def run(self, turn: Any, history: Any, on_token: Any, on_activity: Any = None) -> Any:
        await on_activity("looking_up")
        async with self.container.unit_of_work_factory.begin() as uow:
            await uow.usage.add(UsageRecord(id="call-1", capability=Capability.AGENT, provider="openai", model="m",
                                            tokens_in=1200, tokens_out=80, at=self.container.clock.now()))
            await uow.commit()
        await on_token(REPLY)
        return Result.ok(TurnOutcome(reply=REPLY, tool_calls=1))


def test_turn_metric_has_no_content(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    assert harness.execute(UpdateSettingsCommand(home_currency="EUR"), harness.OWNER).is_success
    harness.container.chat_turns._graph = TalkingAssistant(harness.container)

    async def chat() -> str:
        accepted = (await harness.container.messages.accept(QUESTION, [])).value
        harness.container.chat_turns.start(accepted)
        await harness.container.chat_turns.wait_idle()
        return accepted.reply_id
    reply_id = asyncio.run(chat())

    [metric] = harness.rows("turn_metrics")
    assert metric.id == reply_id and metric.outcome == "ok" and metric.failure_reason is None
    assert metric.steps == ["thinking", "looking_up"]
    assert (metric.tokens_in, metric.tokens_out) == (1200, 80)
    assert metric.duration_ms >= 0 and metric.cards == 0 and metric.files == 0

    stored = " ".join(str(v) for v in dataclasses.asdict(metric).values())
    for said in ("Mercadona", "42,10", "4111", "1234", "groceries", "card"):
        assert said not in stored

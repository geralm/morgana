"""DL-175: a conversation is named once, from its first message, by a short model call that reads the masked text
(INV-10); later messages keep the title. When the model cannot answer, the title is the message's first words."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from app.shared.result import Result
from tests.conftest import Harness, StandIns

FIRST = "how much did I spend on groceries with card 4111 1111 1111 1234 this month?"


class TitleModel:
    def __init__(self, fails: bool = False) -> None:
        self.fails, self.asked = fails, []

    def available(self) -> bool:
        return True

    async def structured(self, system: str, content: list[Any], schema: Any) -> Any:
        self.asked.append(content[0].text)
        if self.fails:
            raise RuntimeError("provider down")
        return Result.ok(schema.model_validate({"title": "  “Groceries this month.” "}))


def _chat(harness: Harness, text: str) -> None:
    async def run() -> None:
        accepted = (await harness.container.messages.accept(text, [])).value
        harness.container.chat_turns.start(accepted)
        await harness.container.chat_turns.wait_idle()
    asyncio.run(run())


def _harness(path: Path, model: TitleModel) -> Harness:
    path.mkdir()
    harness = Harness(path)
    StandIns.install_chat(harness.container, {})
    harness.container.chat_turns._titler._agent_llm = StandIns.Resolver(model)
    return harness


def test_conversation_gets_title_once(tmp_path: Path) -> None:
    model = TitleModel()
    harness = _harness(tmp_path / "named", model)

    _chat(harness, FIRST)
    _chat(harness, "and last month?")

    [conversation] = harness.rows("conversations")
    assert conversation.title == "Groceries this month"
    assert len(model.asked) == 1 and "4111" not in model.asked[0] and "1234" in model.asked[0]


def test_title_falls_back_to_first_words(tmp_path: Path) -> None:
    harness = _harness(tmp_path / "fallback", TitleModel(fails=True))

    _chat(harness, FIRST)

    [conversation] = harness.rows("conversations")
    assert conversation.title == "how much did I spend on…"

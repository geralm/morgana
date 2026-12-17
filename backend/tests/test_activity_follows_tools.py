"""DL-175: while a reply is prepared the chat shows what the assistant is doing. When the model asks for a tool, the
turn reports that tool's step before any word of the reply, and a step is a key, never text (DL-171, AD-21)."""
from __future__ import annotations

import asyncio
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.agents.assistant.activity_steps import ActivitySteps
from app.agents.tools.turn_context import TurnContext
from app.application.conversation.message_service import TurnFacts
from app.domain.models.enums import Mode
from app.shared.result import Result
from tests.conftest import TODAY, Harness, StandIns


class ScriptedModel(BaseChatModel):
    """Asks for `list_catalog` once, then answers in words."""

    asked: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedModel":
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        self.asked += 1
        message = (AIMessage(content="", tool_calls=[{"name": "list_catalog", "args": {}, "id": "call-1"}])
                   if self.asked == 1 else AIMessage(content="Here is your catalog."))
        return ChatResult(generations=[ChatGeneration(message=message)])


class Capability:
    def chat_model(self) -> Any:
        return Result.ok(ScriptedModel())


def test_activity_follows_tools(harness: Harness) -> None:
    graph = harness.container.assistant
    graph._llm = StandIns.Resolver(Capability())
    heard: list[tuple[str, str]] = []

    async def on_token(delta: str) -> None:
        heard.append(("token", delta))

    async def on_activity(step: str) -> None:
        heard.append(("step", step))

    turn = TurnContext("m-1", None, "what is in my catalog?", TurnFacts(Mode.PILOT, "EUR", TODAY, None))
    outcome = asyncio.run(graph.run(turn, [], on_token, on_activity=on_activity))

    assert outcome.is_success and outcome.value.tool_calls == 1
    steps = [value for kind, value in heard if kind == "step"]
    assert steps == ["looking_up"] and heard.index(("step", "looking_up")) < next(
        i for i, (kind, _) in enumerate(heard) if kind == "token")
    assert ActivitySteps.for_tool("propose_category") == "preparing_changes"
    assert ActivitySteps.for_tool("a_tool_not_listed") == ActivitySteps.THINKING

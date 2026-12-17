"""DL-176: a chat turn the AI provider failed says why, so the chat can say what to do. The reason is read from the
error's type, never its message (AD-21). A refused key is not "try again" and is not kept for retry; a typed message
whose provider could not be reached is kept and answered later (DL-140). Real graph, gate and chat turn runner; the model is a stand-in that raises."""
from __future__ import annotations

import asyncio
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel

from app.adapters.llm.provider_gate import GatedChatModel, ProviderGate
from app.application.operations.commands.catalog import UpdateSettingsCommand
from app.application.unprocessed.unanswered_messages import UnansweredMessages
from app.domain.rules.retry_schedule import RetrySchedule
from app.shared.result import Result
from tests.conftest import Harness, StandIns


class OpenAIAuthenticationError(Exception):
    """Named like a provider library's error."""


class APIConnectionError(Exception):
    pass


class FailingModel(BaseChatModel):
    error: Any = None

    @property
    def _llm_type(self) -> str:
        return "failing"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FailingModel":
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> Any:
        raise self.error


def _reply(harness: Harness, error: Exception) -> Any:
    class Capability:
        def chat_model(self) -> Any:
            return Result.ok(GatedChatModel(FailingModel(error=error), ProviderGate()))
    assert harness.execute(UpdateSettingsCommand(home_currency="EUR", timezone="Europe/Madrid"), harness.OWNER).is_success
    harness.container.assistant._llm = StandIns.Resolver(Capability())
    accepted = harness.sync(harness.container.messages.accept_text("how much did I spend?")).value

    async def turn() -> None:
        harness.container.chat_turns.start(accepted)
        await harness.container.chat_turns.wait_idle()
    asyncio.run(turn())
    return next(m for m in harness.sync(harness.container.conversation.recent(10)).value if m.id == accepted.reply_id)


def test_refused_key_is_explained_and_not_retried(harness: Harness) -> None:
    reply = _reply(harness, OpenAIAuthenticationError("Incorrect API key provided: sk-proj-SECRET"))
    assert reply.attachments_json == [{"type": "provider_problem", "reason": "key_refused"}]
    assert reply.content == "The AI provider did not answer."
    assert "SECRET" not in repr(reply)
    assert [i for i in harness.rows("unprocessed") if i.reason_code == RetrySchedule.CODE] == []


def test_lost_connection_is_explained_and_retryable(harness: Harness) -> None:
    reply = _reply(harness, APIConnectionError("connection reset"))
    assert reply.attachments_json == [{"type": "provider_problem", "reason": "no_connection"}]
    assert UnansweredMessages.REPLY in reply.content
    assert len([i for i in harness.rows("unprocessed") if i.reason_code == RetrySchedule.CODE]) == 1
    assert ProviderGate.retryable(APIConnectionError()) and ProviderGate.reason(APIConnectionError()) == "no_connection"


def test_no_credit_is_told_apart_from_a_rate_limit() -> None:
    class RateLimitError(Exception):
        def __init__(self, code: str) -> None:
            super().__init__("limit")
            self.code = code
    assert ProviderGate.reason(RateLimitError("insufficient_quota")) == "no_credit"
    assert ProviderGate.reason(RateLimitError("rate_limit_exceeded")) == "rate_limited"
    assert ProviderGate.reason(ValueError()) == "unknown"

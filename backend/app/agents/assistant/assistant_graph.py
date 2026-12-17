from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agents.assistant.activity_steps import ActivitySteps
from app.agents.assistant.conversation_memory import ConversationMemory
from app.agents.assistant.prompt_builder import PromptBuilder
from app.agents.binding import ToolBinder
from app.agents.tools.turn_context import TurnContext
from app.ports.llm import IAgentLLMResolver, ProviderCallFailed
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class TurnOutcome:
    reply: str
    tool_calls: int


class AssistantGraph:
    """The assistant: a tool-calling loop `agent → tools → agent … → end` (agents.md §3).

    Compiled for every turn with the tools of the current mode (rule 3). No checkpointer and no
    interrupts: history comes from the conversation store (AD-16). Reply text is streamed through
    `on_token` as it is produced.
    """

    MAX_STEPS = 12   # graph steps per turn; a loop longer than this stops with turn_too_long

    def __init__(self, llm: IAgentLLMResolver, binder: ToolBinder, prompts: PromptBuilder) -> None:
        self._llm = llm
        self._binder = binder
        self._prompts = prompts

    async def run(self, turn: TurnContext, history: list[BaseMessage],
                  on_token: Callable[[str], Awaitable[None]],
                  on_activity: Callable[[str], Awaitable[None]] | None = None) -> Result[TurnOutcome, ErrorDetail]:
        resolved = await self._llm.resolve()
        if not resolved.is_success:
            return resolved.propagate()
        model = resolved.value.chat_model()
        if not model.is_success:
            return model.propagate()   # capability_unavailable (A22)
        tools = self._binder.tools_for(turn.facts.mode, turn)
        bound = model.value.bind_tools(tools)

        async def agent(state: MessagesState) -> dict[str, list[BaseMessage]]:
            return {"messages": [await bound.ainvoke(state["messages"])]}

        builder = StateGraph(MessagesState)
        builder.add_node("agent", agent)
        builder.add_node("tools", ToolNode(tools))
        builder.add_edge(START, "agent")
        builder.add_conditional_edges("agent", tools_condition)
        builder.add_edge("tools", "agent")
        graph = builder.compile()

        messages = [SystemMessage(content=self._prompts.system_prompt(turn)), *history, HumanMessage(content=turn.text or ConversationMemory.FILES_ONLY)]
        streamed: list[str] = []
        final: list[BaseMessage] = []
        try:
            async for mode, payload in graph.astream({"messages": messages},
                                                     stream_mode=["messages", "values", "updates"],
                                                     config={"recursion_limit": self.MAX_STEPS}):
                if mode == "updates":
                    await self._report_steps(payload, on_activity)
                elif mode == "messages":
                    chunk, metadata = payload
                    if metadata.get("langgraph_node") == "agent" and isinstance(chunk, AIMessageChunk):
                        delta = self._text(chunk.content)
                        if delta:
                            streamed.append(delta)
                            await on_token(delta)
                else:
                    final = payload["messages"]
        except ProviderCallFailed as failed:   # DL-139: say whether trying later can succeed
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
                "provider_failure", "The AI provider did not answer. Try again in a moment.",
                {"retryable": failed.retryable, "reason": failed.reason}))
        except GraphRecursionError:
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
                "turn_too_long", "That took too many steps. Please split the request."))
        except Exception as error:  # noqa: BLE001 — provider/library errors must not escape the turn
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail(
                "provider_failure", "The AI provider did not answer. Try again in a moment.",
                {"error_type": type(error).__name__, "reason": "unknown"}))
        reply = "".join(streamed)
        if not reply and final and isinstance(final[-1], AIMessage):
            reply = self._text(final[-1].content)
            if reply:
                await on_token(reply)
        tool_calls = sum(1 for m in final if isinstance(m, ToolMessage))
        return Result.ok(TurnOutcome(reply=reply, tool_calls=tool_calls))

    @staticmethod
    async def _report_steps(update: Any, on_activity: Callable[[str], Awaitable[None]] | None) -> None:
        """DL-175: when the model asks for tools, say what it is about to do, one step per kind of tool."""
        if on_activity is None or not isinstance(update, dict):
            return
        for message in (update.get("agent") or {}).get("messages", []):
            steps = dict.fromkeys(ActivitySteps.for_tool(call["name"]) for call in getattr(message, "tool_calls", None) or [])
            for step in steps:
                await on_activity(step)

    @staticmethod
    def _text(content: Any) -> str:
        """String content, or the text blocks of a list content (Anthropic)."""
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(block.get("text", "") for block in content
                           if isinstance(block, dict) and block.get("type") == "text")
        return ""

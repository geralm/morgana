from __future__ import annotations

from app.adapters.llm.chat_model_factory import ChatModelFactory
from app.adapters.llm.langchain_agent_llm import DisabledCapability, LangChainAgentLLM
from app.domain.models.enums import Capability
from app.ports.llm import IAgentLLM
from app.shared.result import ErrorDetail, Result


class AgentLLMResolver:
    """`IAgentLLMResolver`: builds the agent model for each turn. Unconfigured → `DisabledCapability` (A22)."""

    def __init__(self, models: ChatModelFactory) -> None:
        self._models = models

    async def resolve(self) -> Result[IAgentLLM, ErrorDetail]:
        built = await self._models.build(Capability.AGENT)
        if not built.is_success:
            return built.propagate()
        if built.value is None:
            return Result.ok(DisabledCapability(Capability.AGENT))
        return Result.ok(LangChainAgentLLM(built.value.model, built.value.who, self._models.gate))

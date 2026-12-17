from __future__ import annotations

from app.adapters.llm.chat_model_factory import ChatModelFactory
from app.adapters.llm.langchain_agent_llm import DisabledCapability, LangChainVisionLLM
from app.domain.models.enums import Capability
from app.ports.llm import IVisionLLM
from app.shared.result import ErrorDetail, Result


class VisionLLMResolver:
    """`IVisionLLMResolver`: the provider that receives photos (AD-20, A24), built per document so a
    Settings change applies to the next one. Unconfigured → `DisabledCapability` (A22)."""

    def __init__(self, models: ChatModelFactory) -> None:
        self._models = models

    async def resolve(self) -> Result[IVisionLLM, ErrorDetail]:
        built = await self._models.build(Capability.VISION)
        if not built.is_success:
            return built.propagate()
        if built.value is None:
            return Result.ok(DisabledCapability(Capability.VISION))
        return Result.ok(LangChainVisionLLM(built.value.model, built.value.who, self._models.gate))

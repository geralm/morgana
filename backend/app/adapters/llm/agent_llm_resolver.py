from __future__ import annotations

from typing import Any

from app.adapters.llm.anthropic.anthropic_chat_model_builder import AnthropicChatModelBuilder
from app.adapters.llm.debug_tracer import DebugTracer
from app.adapters.llm.langchain_agent_llm import DisabledCapability, LangChainAgentLLM
from app.adapters.llm.llm_callbacks import LlmCallbacks
from app.adapters.llm.local.local_chat_model_builder import LocalChatModelBuilder
from app.adapters.llm.openai.openai_chat_model_builder import OpenAiChatModelBuilder
from app.adapters.llm.usage_recorder import ProviderIdentity, UsageRecorder
from app.domain.models.enums import Capability, ProviderKind
from app.ports.llm import IAgentLLM
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.secrets import ISecretStore
from app.shared.result import ErrorDetail, Result


class AgentLLMResolver:
    """`IAgentLLMResolver`: builds the agent model from settings and the secret store for each turn.

    Missing provider or key → `DisabledCapability` (A22). Also deletes debug traces once tracing
    is off or expired (architecture.md §7).
    """

    def __init__(self, units: IUnitOfWorkFactory, secrets: ISecretStore, recorder: UsageRecorder,
                 tracer: DebugTracer) -> None:
        self._units = units
        self._secrets = secrets
        self._recorder = recorder
        self._tracer = tracer
        self._openai = OpenAiChatModelBuilder()
        self._anthropic = AnthropicChatModelBuilder()
        self._local = LocalChatModelBuilder()

    async def resolve(self) -> Result[IAgentLLM, ErrorDetail]:
        async with self._units.read() as uow:
            settings = await uow.settings.get()
        if not settings.is_success:
            return settings
        until = settings.value.debug_tracing_until if settings.value else None
        await self._tracer.purge_if_inactive(until)
        config: dict[str, Any] = (settings.value.capabilities_json if settings.value else {}).get("agent") or {}
        if not config.get("provider") or not config.get("model"):
            return Result.ok(DisabledCapability(Capability.AGENT))
        key: str | None = None
        if config.get("secret_name"):
            secret = await self._secrets.get(config["secret_name"])
            if not secret.is_success:
                return secret
            key = secret.value
        provider = ProviderKind(config["provider"])
        who = ProviderIdentity(Capability.AGENT, provider.value, config["model"],
                               config.get("price_in_micros"), config.get("price_out_micros"))
        callbacks = [LlmCallbacks(who, self._recorder, self._tracer, until)]
        if provider is ProviderKind.LOCAL:
            model = self._local.build(who.model, config["endpoint"], key, callbacks)
        elif not key:
            return Result.ok(DisabledCapability(Capability.AGENT))
        elif provider is ProviderKind.OPENAI:
            model = self._openai.build(who.model, key, callbacks)
        else:
            model = self._anthropic.build(who.model, key, callbacks)
        return Result.ok(LangChainAgentLLM(model, who))

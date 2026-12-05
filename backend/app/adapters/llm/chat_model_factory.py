from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel

from app.adapters.llm.anthropic.anthropic_chat_model_builder import AnthropicChatModelBuilder
from app.adapters.llm.debug_tracer import DebugTracer
from app.adapters.llm.llm_callbacks import LlmCallbacks
from app.adapters.llm.local.local_chat_model_builder import LocalChatModelBuilder
from app.adapters.llm.openai.openai_chat_model_builder import OpenAiChatModelBuilder
from app.adapters.llm.usage_recorder import ProviderIdentity, UsageRecorder
from app.domain.models.enums import Capability, ProviderKind
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.secrets import ISecretStore
from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class BuiltModel:
    model: BaseChatModel
    who: ProviderIdentity


class ChatModelFactory:
    """Builds the chat model of one capability from current settings and the secret store (AD-6).

    `None` = the capability has no provider, model or key (A22). Also deletes debug traces once
    tracing is off or expired (architecture.md §7).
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

    async def build(self, capability: Capability) -> Result[BuiltModel | None, ErrorDetail]:
        async with self._units.read() as uow:
            settings = await uow.settings.get()
        if not settings.is_success:
            return settings
        until = settings.value.debug_tracing_until if settings.value else None
        await self._tracer.purge_if_inactive(until)
        config: dict[str, Any] = (settings.value.capabilities_json if settings.value else {}).get(capability.value) or {}
        if not config.get("provider") or not config.get("model"):
            return Result.ok(None)
        key: str | None = None
        if config.get("secret_name"):
            secret = await self._secrets.get(config["secret_name"])
            if not secret.is_success:
                return secret
            key = secret.value
        provider = ProviderKind(config["provider"])
        who = ProviderIdentity(capability, provider.value, config["model"],
                               config.get("price_in_micros"), config.get("price_out_micros"))
        callbacks = [LlmCallbacks(who, self._recorder, self._tracer, until)]
        if provider is ProviderKind.LOCAL:
            return Result.ok(BuiltModel(self._local.build(who.model, config["endpoint"], key, callbacks), who))
        if not key:
            return Result.ok(None)
        if provider is ProviderKind.OPENAI:
            return Result.ok(BuiltModel(self._openai.build(who.model, key, callbacks), who))
        return Result.ok(BuiltModel(self._anthropic.build(who.model, key, callbacks), who))

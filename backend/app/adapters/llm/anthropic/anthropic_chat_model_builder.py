from __future__ import annotations

from langchain_anthropic import ChatAnthropic
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel

from app.adapters.llm.provider_gate import ProviderGate


class AnthropicChatModelBuilder:
    """Anthropic (Claude) chat model for the agent capability (AD-6)."""

    TIMEOUT_SECONDS = ProviderGate.TIMEOUT_SECONDS   # DL-137
    MAX_RETRIES = ProviderGate.MAX_RETRIES
    MAX_TOKENS = 4096

    def build(self, model: str, api_key: str, callbacks: list[BaseCallbackHandler]) -> BaseChatModel:
        return ChatAnthropic(model_name=model, api_key=api_key, max_tokens=self.MAX_TOKENS,
                             default_request_timeout=self.TIMEOUT_SECONDS, max_retries=self.MAX_RETRIES,
                             callbacks=callbacks)

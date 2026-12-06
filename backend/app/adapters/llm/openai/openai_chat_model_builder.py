from __future__ import annotations

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from app.adapters.llm.provider_gate import ProviderGate


class OpenAiChatModelBuilder:
    """OpenAI chat model for the agent capability (AD-6). `stream_usage` makes streamed calls report tokens."""

    TIMEOUT_SECONDS = ProviderGate.TIMEOUT_SECONDS   # DL-137
    MAX_RETRIES = ProviderGate.MAX_RETRIES

    def build(self, model: str, api_key: str, callbacks: list[BaseCallbackHandler]) -> BaseChatModel:
        return ChatOpenAI(model=model, api_key=api_key, stream_usage=True, timeout=self.TIMEOUT_SECONDS,
                          max_retries=self.MAX_RETRIES, callbacks=callbacks)

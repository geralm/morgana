from __future__ import annotations

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI


class OpenAiChatModelBuilder:
    """OpenAI chat model for the agent capability (AD-6). `stream_usage` makes streamed calls report tokens."""

    TIMEOUT_SECONDS = 60
    MAX_RETRIES = 2

    def build(self, model: str, api_key: str, callbacks: list[BaseCallbackHandler]) -> BaseChatModel:
        return ChatOpenAI(model=model, api_key=api_key, stream_usage=True, timeout=self.TIMEOUT_SECONDS,
                          max_retries=self.MAX_RETRIES, callbacks=callbacks)

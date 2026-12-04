from __future__ import annotations

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI


class LocalChatModelBuilder:
    """Any OpenAI-compatible endpoint (Ollama, LM Studio, …) for the agent capability (AD-6).

    Local servers are often slower, so the timeout is longer; a key is optional.
    """

    TIMEOUT_SECONDS = 180
    MAX_RETRIES = 1
    NO_KEY = "not-needed"

    def build(self, model: str, endpoint: str, api_key: str | None,
              callbacks: list[BaseCallbackHandler]) -> BaseChatModel:
        return ChatOpenAI(model=model, base_url=endpoint, api_key=api_key or self.NO_KEY, stream_usage=True,
                          timeout=self.TIMEOUT_SECONDS, max_retries=self.MAX_RETRIES, callbacks=callbacks)

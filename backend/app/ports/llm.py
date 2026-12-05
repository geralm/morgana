from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel

from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class ContentPart:
    """One part of a model input: text, or an image (bytes + MIME type)."""

    text: str | None = None
    image: bytes | None = None
    mime_type: str | None = None


class IAgentLLM(Protocol):
    """The `agent` capability (ports.md "LLM capabilities", AD-6).

    An unconfigured capability returns `capability_unavailable` (A22) instead of raising, so callers
    can tell the owner (conventions.md §2). Adapters record a `usage` row per call and never log
    content unless debug tracing is on (AD-21).
    """

    def chat_model(self) -> Result[Any, ErrorDetail]:
        """A LangChain chat model for LangGraph. The only LangChain type that crosses a port; used by agents/ only."""
        ...

    async def structured(self, system: str, content: list[ContentPart],
                         schema: type[BaseModel]) -> Result[BaseModel, ErrorDetail]: ...


class IVisionLLM(Protocol):
    """The `vision` capability (ports.md, AD-20): reads a photo straight into `schema`.
    Unconfigured → `capability_unavailable` (A22). The photo leaves the instance unmasked (A24)."""

    def available(self) -> bool:
        """False when no provider is set: the photo is kept and not read (agents.md §2 `read`)."""
        ...

    async def extract(self, image: bytes, mime_type: str, schema: type[BaseModel],
                      instructions: str) -> Result[BaseModel, ErrorDetail]: ...


class IVisionLLMResolver(Protocol):
    async def resolve(self) -> Result[IVisionLLM, ErrorDetail]: ...


class IAgentLLMResolver(Protocol):
    """Builds the `agent` capability from current settings and secrets, once per turn, so a provider
    change applies to the next message. Unconfigured → a disabled capability (A22)."""

    async def resolve(self) -> Result[IAgentLLM, ErrorDetail]: ...


@dataclass(frozen=True)
class Embeddings:
    """Vectors for texts, in order, and the model that made them (vectors of different models never mix)."""

    model: str
    vectors: list[list[float]]


class IEmbedder(Protocol):
    """The `embeddings` capability (ports.md `IEmbedder.embed(texts)`, DL-78): optional. Unconfigured →
    `capability_unavailable`; callers then go on without similar items."""

    async def embed(self, texts: list[str]) -> Result[Embeddings, ErrorDetail]: ...

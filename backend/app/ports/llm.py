from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel

from app.domain.models.enums import ProviderKind
from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class ContentPart:
    """One part of a model input: text, or an image (bytes + MIME type)."""

    text: str | None = None
    image: bytes | None = None
    mime_type: str | None = None


class ProviderCallFailed(Exception):
    """Raised by the chat model given to LangGraph (`IAgentLLM.chat_model`) when the provider call fails, in place
    of the library's own exception (rule 14). `retryable`: trying later can succeed (DL-139). `reason`: why, as a
    key the chat explains to the owner (DL-176): key_refused, no_credit, rate_limited, no_connection, timeout,
    provider_down, model_not_found, request_refused or unknown."""

    def __init__(self, retryable: bool, reason: str = "unknown") -> None:
        super().__init__("provider call failed")
        self.retryable = retryable
        self.reason = reason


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
class Transcript:
    """What a voice note says, as the provider heard it (FR-CAP-2). Not yet masked."""

    text: str


class ITranscriber(Protocol):
    """The `transcription` capability (ports.md `ITranscriber`, AD-6). Unconfigured → `capability_unavailable`
    (A22). The audio leaves the instance as recorded; the transcript is masked by the caller (INV-10)."""

    def available(self) -> bool: ...

    async def transcribe(self, audio: bytes, mime_type: str,
                         language_hint: str | None) -> Result[Transcript, ErrorDetail]: ...


class ITranscriberResolver(Protocol):
    """Builds the transcriber from current settings per voice note, so a Settings change applies to the next one."""

    async def resolve(self) -> Result[ITranscriber, ErrorDetail]: ...


@dataclass(frozen=True)
class Embeddings:
    """Vectors for texts, in order, and the model that made them (vectors of different models never mix)."""

    model: str
    vectors: list[list[float]]


class IEmbedder(Protocol):
    """The `embeddings` capability (ports.md `IEmbedder.embed(texts)`, DL-78): optional. Unconfigured →
    `capability_unavailable`; callers then go on without similar items."""

    async def embed(self, texts: list[str]) -> Result[Embeddings, ErrorDetail]: ...


@dataclass(frozen=True)
class ModelOption:
    """One model a provider offers for a key (owner testing note 2, DL-143). `accepts_images` is what the provider's
    own model information says: True or False, or None when it says nothing (never guessed, DL-144). `recommended`
    marks the model Morgana suggests for this provider (DL-184)."""

    id: str
    accepts_images: bool | None = None
    recommended: bool = False


class IModelCatalog(Protocol):
    """The models a provider lists for a key, asked live (DL-143). The key is used for this call only."""

    async def models(self, provider: ProviderKind, api_key: str | None,
                     endpoint: str | None) -> Result[list[ModelOption], ErrorDetail]: ...

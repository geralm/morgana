from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class Feedback:
    """What the owner chose to send to the Morgana team (DL-175): stars, words, and the app's version and language.
    Never financial data; the text is already masked (INV-10)."""

    rating: int          # 0–5; 0 = no stars chosen
    text: str
    version: str
    language: str
    diagnostics: dict[str, Any] | None = None   # DL-178: only when the owner ticked the box; counts only


class IFeedbackChannel(Protocol):
    """Where feedback goes: the team's relay (DL-175). Not configured → feedback is off on this instance."""

    def configured(self) -> bool: ...

    async def send(self, feedback: Feedback) -> Result[None, ErrorDetail]: ...

from __future__ import annotations

import time
from collections import deque
from typing import Any

from app.application.support.diagnostics_report import DiagnosticsReport
from app.domain.rules.card_number_masker import CardNumberMasker
from app.ports.support import Feedback, IFeedbackChannel
from app.shared.result import ErrorDetail, ErrorType, Result


class FeedbackSender:
    """Sends the owner's stars and words to the Morgana team (DL-175), only when the owner presses Send. Card numbers
    are masked first (INV-10). At most 5 sends an hour, so a stuck button cannot flood the team's channel. Logs never
    hold the text (AD-21). Anonymous usage details go along only when the owner ticked the box (DL-178)."""

    MAX_TEXT = 2000
    PER_HOUR = 5

    def __init__(self, channel: IFeedbackChannel, masker: CardNumberMasker, diagnostics: DiagnosticsReport) -> None:
        self._channel = channel
        self._diagnostics = diagnostics
        self._masker = masker
        self._sent: deque[float] = deque()

    def available(self) -> bool:
        return self._channel.configured()

    async def preview(self, version: str, language: str) -> Result[dict[str, Any], ErrorDetail]:
        """Exactly the usage details a send would add now, for the owner to read first (DL-178)."""
        return await self._diagnostics.build(version, language)

    async def send(self, rating: int, text: str, version: str, language: str,
                   include_diagnostics: bool = False) -> Result[None, ErrorDetail]:
        words = text.strip()
        if not 0 <= rating <= 5 or len(words) > self.MAX_TEXT or (rating == 0 and not words):
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_feedback", "Choose from 1 to 5 stars or write a few words.",
                {"fields": {"rating": "0_to_5", "text": f"max_{self.MAX_TEXT}"}}))
        if not self._channel.configured():
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("feedback_unavailable", "Feedback is not set up here."))
        now = time.monotonic()
        while self._sent and now - self._sent[0] > 3600:
            self._sent.popleft()
        if len(self._sent) >= self.PER_HOUR:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "too_many_attempts", "Thanks! You have sent a lot of feedback this hour; try again later."))
        details = await self._diagnostics.build(version, language) if include_diagnostics else None
        if details is not None and not details.is_success:
            return details.propagate()
        sent = await self._channel.send(Feedback(rating, self._masker.mask(words), version[:20], language[:10],
                                                 details.value if details is not None else None))
        if sent.is_success:
            self._sent.append(now)
        return sent

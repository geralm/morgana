from __future__ import annotations

from app.application.conversation.conversation_store import ConversationStore
from app.domain.models.conversation import ConversationMessage
from app.domain.models.enums import MessageRole
from app.shared.result import ErrorDetail, ErrorType, Result


class MessageRating:
    """👍/👎 on an assistant reply (DL-178), kept with the reply on this instance; sent nowhere by itself. A 👎 may
    say why. Rating null clears it. Not financial data: no operation, no audit (DL-41)."""

    REASONS = ("wrong_figure", "misread_document", "did_not_understand", "too_slow", "other")

    def __init__(self, store: ConversationStore) -> None:
        self._store = store

    async def rate(self, message_id: str, rating: int | None, reason: str | None
                   ) -> Result[ConversationMessage, ErrorDetail]:
        if rating not in (1, -1, None) or (reason is not None and (rating != -1 or reason not in self.REASONS)):
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "validation_failed", "Rate 1 or -1; a reason goes only with -1.",
                {"fields": {"rating": "1_or_-1", "reason": "|".join(self.REASONS)}}))
        found = await self._store.get(message_id)
        if not found.is_success:
            return found.propagate()
        if found.value is None or found.value.role is not MessageRole.ASSISTANT:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "No reply to rate."))
        rated = await self._store.rate(message_id, rating, reason)
        if not rated.is_success:
            return rated.propagate()
        return Result.ok(rated.value) if rated.value is not None else Result.fail(
            ErrorType.NOT_FOUND, ErrorDetail("not_found", "No reply to rate."))

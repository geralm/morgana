from __future__ import annotations

from app.api.schemas.api_model import ApiModel


class FeedbackStatus(ApiModel):
    """Whether this instance can send feedback (DL-175): off when no relay address is configured."""

    available: bool


class FeedbackSent(ApiModel):
    sent: bool

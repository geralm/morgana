from __future__ import annotations

from app.api.schemas.api_model import ApiModel


class ConversationView(ApiModel):
    """The current conversation (DL-175). `title` is None until its first message named it."""

    id: str
    title: str | None

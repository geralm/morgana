from __future__ import annotations

from app.api.schemas.api_model import ApiModel


class LoginAnswer(ApiModel):
    session_id: str
    expires_at: str


class LoggedOut(ApiModel):
    logged_out: bool


class SessionView(ApiModel):
    id: str
    created_at: str
    last_seen_at: str
    expires_at: str
    user_agent: str | None
    current: bool


class SessionRevoked(ApiModel):
    revoked: str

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


class TermsAccepted(ApiModel):
    """DL-177: the Terms of Use version (its date) the user accepted, and when."""

    version: str
    at: str


class CurrentUserView(ApiModel):
    """`/api/me` (DL-173): the logged-in user. Never a password or its hash."""

    id: str
    email: str | None
    display_name: str | None
    avatar_url: str | None
    email_verified: bool
    created_at: str
    last_login_at: str | None
    terms_accepted: TermsAccepted | None


class PasswordChanged(ApiModel):
    other_sessions_ended: int

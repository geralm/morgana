from __future__ import annotations

import dataclasses
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.models.access import Session
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class IssuedSession:
    """A new session. `token` goes only into the cookie; the store keeps its hash."""

    session_id: str
    token: str
    expires_at: datetime


@dataclass(frozen=True)
class SessionView:
    """`GET /auth/sessions` (Settings → Sessions)."""

    id: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    user_agent: str | None
    current: bool


class SessionIssuer:
    """Sessions of a logged-in user (AD-17, architecture.md §5, DL-40, DL-41, DL-173). Whoever proved who the user is
    (`PasswordLogin` today, an OAuth provider later) asks for a session here; each session belongs to one user.

    Sessions last 90 days and slide: each use moves the expiry forward. To avoid a write on every
    request, `last_seen_at` and the expiry are refreshed at most once per `TOUCH_INTERVAL`.
    """

    LIFETIME = timedelta(days=90)
    TOUCH_INTERVAL = timedelta(hours=1)
    USER_AGENT_MAX = 200

    def __init__(self, units: IUnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._units = units
        self._clock = clock
        self._ids = ids

    async def issue(self, user_id: str, user_agent: str | None) -> Result[IssuedSession, ErrorDetail]:
        """A new session for a user (after login, or right after setup)."""
        token = secrets.token_urlsafe(32)
        now = self._clock.now()
        session = Session(id=self._ids.new_id(), token_hash=self._hash(token), created_at=now, last_seen_at=now,
                          expires_at=now + self.LIFETIME,
                          user_agent=user_agent[: self.USER_AGENT_MAX] if user_agent else None, user_id=user_id)
        async with self._units.begin() as uow:
            added = await uow.sessions.add(session)
            if not added.is_success:
                return added.propagate()
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        return Result.ok(IssuedSession(session.id, token, session.expires_at))

    async def authenticate(self, token: str | None) -> Result[Session, ErrorDetail]:
        if not token:
            return self._unauthorized()
        async with self._units.read() as uow:
            found = await uow.sessions.find(Filter.where(token_hash=self._hash(token)))
        if not found.is_success:
            return found.propagate()
        now = self._clock.now()
        session = found.value[0] if found.value else None
        if session is None or session.revoked or session.expires_at <= now or session.user_id is None:
            return self._unauthorized()
        if now - session.last_seen_at < self.TOUCH_INTERVAL:
            return Result.ok(session)
        touched = dataclasses.replace(session, last_seen_at=now, expires_at=now + self.LIFETIME)
        async with self._units.begin() as uow:
            updated = await uow.sessions.update(touched)
            if not updated.is_success:
                return updated.propagate()
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        return Result.ok(touched)

    async def list_sessions(self, current: Session) -> Result[list[SessionView], ErrorDetail]:
        """The user's own open sessions."""
        now = self._clock.now()
        async with self._units.read() as uow:
            found = await uow.sessions.find(Filter.where(revoked=False, user_id=current.user_id),
                                            order_by=["-last_seen_at"])
        if not found.is_success:
            return found.propagate()
        return Result.ok([SessionView(s.id, s.created_at, s.last_seen_at, s.expires_at, s.user_agent,
                                      s.id == current.id) for s in found.value if s.expires_at > now])

    async def revoke(self, session_id: str, user_id: str | None) -> Result[None, ErrorDetail]:
        """Ends one of the user's own sessions; another user's session is not found."""
        async with self._units.begin() as uow:
            found = await uow.sessions.get(session_id)
            if not found.is_success:
                return found.propagate()
            if found.value is None or found.value.user_id != user_id:
                return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Session not found."))
            if found.value.revoked:
                return Result.ok(None)
            updated = await uow.sessions.update(dataclasses.replace(found.value, revoked=True))
            if not updated.is_success:
                return updated.propagate()
            committed = await uow.commit()
            return committed if not committed.is_success else Result.ok(None)

    async def end_all(self, user_id: str, keep: str | None = None) -> Result[int, ErrorDetail]:
        """Ends every open session of a user except `keep` (after a password or login change); returns how many."""
        async with self._units.begin() as uow:
            found = await uow.sessions.find(Filter.where(revoked=False, user_id=user_id))
            if not found.is_success:
                return found.propagate()
            ended = [s for s in found.value if s.id != keep]
            for session in ended:
                updated = await uow.sessions.update(dataclasses.replace(session, revoked=True))
                if not updated.is_success:
                    return updated.propagate()
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        return Result.ok(len(ended))

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    @staticmethod
    def _unauthorized() -> Result[Session, ErrorDetail]:
        return Result.fail(ErrorType.UNAUTHORIZED, ErrorDetail("unauthorized", "Please log in."))

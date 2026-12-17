from __future__ import annotations

import asyncio

from app.application.auth.session_issuer import SessionIssuer
from app.application.auth.user_directory import UserDirectory
from app.domain.models.access import Session, User
from app.ports.security import IPasswordHasher
from app.shared.result import ErrorDetail, ErrorType, Result


class AccountService:
    """Settings › Account (DL-173): a user's own email, display name and password. Changing the email or the
    password asks for the current password; a new password ends the user's other sessions."""

    def __init__(self, users: UserDirectory, sessions: SessionIssuer, hasher: IPasswordHasher) -> None:
        self._users = users
        self._sessions = sessions
        self._hasher = hasher

    async def get(self, session: Session) -> Result[User, ErrorDetail]:
        found = await self._users.get(session.user_id or "")
        if not found.is_success:
            return found.propagate()
        if found.value is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "User not found."))
        return Result.ok(found.value)

    async def update(self, session: Session, email: str | None, display_name: str | None, change_name: bool,
                     current_password: str | None) -> Result[User, ErrorDetail]:
        user = await self.get(session)
        if not user.is_success:
            return user
        result: Result[User, ErrorDetail] = user
        if email is not None and email.strip().lower() != user.value.email:
            checked = await self._check(user.value.id, current_password)
            if not checked.is_success:
                return checked.propagate()
            result = await self._users.change_email(user.value.id, email)
            if not result.is_success:
                return result
        if change_name:
            result = await self._users.change_profile(user.value.id, display_name)
        return result

    async def change_password(self, session: Session, current_password: str, new_password: str
                              ) -> Result[int, ErrorDetail]:
        """Returns how many other sessions were ended."""
        user = await self.get(session)
        if not user.is_success:
            return user.propagate()
        checked = await self._check(user.value.id, current_password)
        if not checked.is_success:
            return checked.propagate()
        changed = await self._users.change_password(user.value.id, new_password)
        if not changed.is_success:
            return changed.propagate()
        return await self._sessions.end_all(user.value.id, keep=session.id)

    async def _check(self, user_id: str, password: str | None) -> Result[None, ErrorDetail]:
        identity = await self._users.password_identity(user_id)
        if not identity.is_success:
            return identity.propagate()
        secret = identity.value.secret_hash if identity.value is not None else None
        if not password or secret is None or not await asyncio.to_thread(self._hasher.verify, secret, password):
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "wrong_password", "The current password is not right.", {"fields": {"current_password": "wrong"}}))
        return Result.ok(None)

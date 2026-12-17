from __future__ import annotations

import asyncio

from app.application.auth.login_rate_limiter import LoginRateLimiter
from app.application.auth.user_directory import UserDirectory
from app.domain.models.access import IdentityProvider, User, UserStatus
from app.domain.models.filter import Filter
from app.domain.rules.email_address import EmailAddress
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.security import IPasswordHasher
from app.shared.result import ErrorDetail, ErrorType, Result


class PasswordLogin:
    """Email and password → the user (DL-173, AD-17). A wrong email and a wrong password get the same answer, and an
    unknown email still costs one hash check, so neither the answer nor its timing tells which emails exist. Failed
    attempts are throttled (`LoginRateLimiter`)."""

    _WRONG = "Wrong email or password."

    def __init__(self, units: IUnitOfWorkFactory, hasher: IPasswordHasher, limiter: LoginRateLimiter,
                 users: UserDirectory) -> None:
        self._units = units
        self._hasher = hasher
        self._limiter = limiter
        self._users = users
        self._decoy: str | None = None   # a hash to check against when the email is unknown; made on first use

    async def verify(self, email: str, password: str) -> Result[User, ErrorDetail]:
        wait = self._limiter.retry_after_seconds()
        if wait:
            return Result.fail(ErrorType.UNAUTHORIZED, ErrorDetail(
                "too_many_attempts", "Too many failed logins. Try again shortly.", {"retry_after": wait}))
        parsed = EmailAddress().parse(email)
        subject = parsed.value if parsed.is_success else ""
        async with self._units.read() as uow:
            identities = await uow.identities.find(Filter.where(provider=IdentityProvider.PASSWORD, subject=subject))
            if not identities.is_success:
                return identities.propagate()
            identity = identities.value[0] if identities.value else None
            user = await uow.users.get(identity.user_id) if identity else None
        if user is not None and not user.is_success:
            return user.propagate()
        if self._decoy is None:
            self._decoy = await asyncio.to_thread(self._hasher.hash, "decoy password, never matched")
        secret = identity.secret_hash if identity is not None and identity.secret_hash else self._decoy
        matches = await asyncio.to_thread(self._hasher.verify, secret, password)
        found = user.value if user is not None else None
        if not matches or identity is None or found is None or found.status is not UserStatus.ACTIVE:
            self._limiter.record_failure()
            return Result.fail(ErrorType.UNAUTHORIZED, ErrorDetail("unauthorized", self._WRONG))
        recorded = await self._users.record_login(found, identity)
        return recorded.propagate() if not recorded.is_success else Result.ok(found)

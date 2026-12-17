from __future__ import annotations

import asyncio
import dataclasses

from app.domain.models.access import IdentityProvider, User, UserIdentity
from app.domain.models.filter import Filter
from app.domain.rules.email_address import EmailAddress
from app.domain.rules.password_rule import PasswordRule
from app.ports.persistence import IUnitOfWork, IUnitOfWorkFactory
from app.ports.security import IPasswordHasher
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result


class UserDirectory:
    """Users and their password identities (DL-173). The only writer of `user` and `user_identity`; written without
    audit, like sessions (DL-41). Emails are unique: the store has no unique index, so it is checked inside the same
    unit of work, and one writer at a time (DL-34) keeps that safe. Passwords are kept only as argon2id hashes."""

    def __init__(self, units: IUnitOfWorkFactory, hasher: IPasswordHasher, clock: Clock, ids: IdGenerator) -> None:
        self._units = units
        self._hasher = hasher
        self._clock = clock
        self._ids = ids
        self._emails = EmailAddress()
        self._passwords = PasswordRule()

    def new_user(self, email: str, password_hash: str) -> tuple[User, UserIdentity]:
        """A user and its password identity, not yet stored (setup and restore add them in their own commit)."""
        now = self._clock.now()
        user = User(id=self._ids.new_id(), email=email, created_at=now, updated_at=now)
        return user, UserIdentity(id=self._ids.new_id(), user_id=user.id, provider=IdentityProvider.PASSWORD,
                                  subject=email, secret_hash=password_hash, created_at=now)

    async def prepare(self, email: str, password: str) -> Result[tuple[User, UserIdentity], ErrorDetail]:
        """Checks an email and a new password and hashes the password: a user ready to add."""
        parsed = self._emails.parse(email)
        if not parsed.is_success:
            return parsed.propagate()
        allowed = self._passwords.check(password)
        if not allowed.is_success:
            return allowed.propagate()
        return Result.ok(self.new_user(parsed.value, await asyncio.to_thread(self._hasher.hash, password)))

    async def add(self, uow: IUnitOfWork, user: User, identity: UserIdentity) -> Result[None, ErrorDetail]:
        """Adds a prepared user inside the caller's unit of work, refusing an email already taken."""
        taken = await self._email_taken(uow, user.email or "", user.id)
        if not taken.is_success:
            return taken.propagate()
        for added in (await uow.users.add(user), await uow.identities.add(identity)):
            if not added.is_success:
                return added.propagate()
        return Result.ok(None)

    async def get(self, user_id: str) -> Result[User | None, ErrorDetail]:
        async with self._units.read() as uow:
            return await uow.users.get(user_id)

    async def only_user(self) -> Result[User | None, ErrorDetail]:
        """The instance's one user (single owner until sharing exists)."""
        async with self._units.read() as uow:
            found = await uow.users.find(Filter.all(), order_by=["created_at"])
        if not found.is_success:
            return found.propagate()
        return Result.ok(found.value[0] if found.value else None)

    async def password_identity(self, user_id: str) -> Result[UserIdentity | None, ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.identities.find(Filter.where(user_id=user_id, provider=IdentityProvider.PASSWORD))
        if not found.is_success:
            return found.propagate()
        return Result.ok(found.value[0] if found.value else None)

    async def set_login(self, user_id: str, email: str, password: str) -> Result[User, ErrorDetail]:
        """Sets the email and the password together (the `set-login` command); creates the password identity if the
        user has none."""
        parsed = self._emails.parse(email)
        if not parsed.is_success:
            return parsed.propagate()
        allowed = self._passwords.check(password)
        if not allowed.is_success:
            return allowed.propagate()
        password_hash = await asyncio.to_thread(self._hasher.hash, password)
        return await self._update(user_id, parsed.value, password_hash)

    async def change_email(self, user_id: str, email: str) -> Result[User, ErrorDetail]:
        parsed = self._emails.parse(email)
        if not parsed.is_success:
            return parsed.propagate()
        return await self._update(user_id, parsed.value, None)

    async def change_password(self, user_id: str, password: str) -> Result[User, ErrorDetail]:
        allowed = self._passwords.check(password, "new_password")
        if not allowed.is_success:
            return allowed.propagate()
        return await self._update(user_id, None, await asyncio.to_thread(self._hasher.hash, password))

    async def change_profile(self, user_id: str, display_name: str | None) -> Result[User, ErrorDetail]:
        async with self._units.begin() as uow:
            found = await self._user(uow, user_id)
            if not found.is_success:
                return found.propagate()
            user = dataclasses.replace(found.value, display_name=(display_name or "").strip() or None,
                                       updated_at=self._clock.now())
            updated = await uow.users.update(user)
            if not updated.is_success:
                return updated.propagate()
            committed = await uow.commit()
            return committed.propagate() if not committed.is_success else Result.ok(user)

    async def record_login(self, user: User, identity: UserIdentity) -> Result[None, ErrorDetail]:
        now = self._clock.now()
        async with self._units.begin() as uow:
            for updated in (await uow.users.update(dataclasses.replace(user, last_login_at=now)),
                            await uow.identities.update(dataclasses.replace(identity, last_used_at=now))):
                if not updated.is_success:
                    return updated.propagate()
            committed = await uow.commit()
            return committed if not committed.is_success else Result.ok(None)

    async def accept_terms(self, user_id: str, version: str) -> Result[User, ErrorDetail]:
        """DL-177: which Terms of Use the user accepted and when, in `system_metadata["terms_accepted"]`."""
        async with self._units.begin() as uow:
            found = await self._user(uow, user_id)
            if not found.is_success:
                return found.propagate()
            now = self._clock.now()
            metadata = {**found.value.system_metadata, "terms_accepted": {"version": version, "at": now.isoformat()}}
            user = dataclasses.replace(found.value, system_metadata=metadata, updated_at=now)
            updated = await uow.users.update(user)
            if not updated.is_success:
                return updated.propagate()
            committed = await uow.commit()
            return committed.propagate() if not committed.is_success else Result.ok(user)

    async def _update(self, user_id: str, email: str | None, password_hash: str | None) -> Result[User, ErrorDetail]:
        """A new email (user and password subject together) and/or a new password hash, in one commit."""
        now = self._clock.now()
        async with self._units.begin() as uow:
            found = await self._user(uow, user_id)
            if not found.is_success:
                return found.propagate()
            user = found.value
            if email is not None and email != user.email:
                taken = await self._email_taken(uow, email, user_id)
                if not taken.is_success:
                    return taken.propagate()
                # a new address is not verified until recovery exists to verify it
                user = dataclasses.replace(user, email=email, email_verified_at=None)
            user = dataclasses.replace(user, updated_at=now)
            identities = await uow.identities.find(Filter.where(user_id=user_id, provider=IdentityProvider.PASSWORD))
            if not identities.is_success:
                return identities.propagate()
            if identities.value:
                identity = identities.value[0]
                identity = dataclasses.replace(identity, subject=user.email or identity.subject,
                                               secret_hash=password_hash or identity.secret_hash)
                written = await uow.identities.update(identity)
            elif password_hash is not None and user.email is not None:
                written = await uow.identities.add(UserIdentity(
                    id=self._ids.new_id(), user_id=user_id, provider=IdentityProvider.PASSWORD, subject=user.email,
                    secret_hash=password_hash, created_at=now))
            else:
                written = Result.ok(None)
            if not written.is_success:
                return written.propagate()
            updated = await uow.users.update(user)
            if not updated.is_success:
                return updated.propagate()
            committed = await uow.commit()
            return committed.propagate() if not committed.is_success else Result.ok(user)

    @staticmethod
    async def _user(uow: IUnitOfWork, user_id: str) -> Result[User, ErrorDetail]:
        found = await uow.users.get(user_id)
        if not found.is_success:
            return found.propagate()
        if found.value is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "User not found."))
        return Result.ok(found.value)

    @staticmethod
    async def _email_taken(uow: IUnitOfWork, email: str, user_id: str) -> Result[None, ErrorDetail]:
        found = await uow.users.find(Filter.where(email=email))
        if not found.is_success:
            return found.propagate()
        if any(other.id != user_id for other in found.value):
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "email_taken", "Another user has this email.", {"fields": {"email": "taken"}}))
        return Result.ok(None)

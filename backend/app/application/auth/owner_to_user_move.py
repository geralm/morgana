from __future__ import annotations

import dataclasses
import logging

from app.domain.models.access import IdentityProvider, User, UserIdentity
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, Result

_logger = logging.getLogger("app")


class OwnerToUserMove:
    """At start, once (DL-173): the owner of an instance set up before user accounts becomes a user with a password
    identity holding the same hash, and its open sessions get that user, so nobody is logged out. The owner had no
    email: the user is given one in Settings › Account, or with the `set-login` command. Then the owner row goes."""

    def __init__(self, units: IUnitOfWorkFactory, clock: Clock, ids: IdGenerator) -> None:
        self._units = units
        self._clock = clock
        self._ids = ids

    async def run(self) -> Result[bool, ErrorDetail]:
        """True when an owner was moved."""
        async with self._units.begin() as uow:
            owners = await uow.owner.find(Filter.all())
            if not owners.is_success:
                return owners.propagate()
            if not owners.value:
                return Result.ok(False)
            owner = owners.value[0]
            user = User(id=owner.id, email=None, created_at=owner.created_at, updated_at=self._clock.now())
            identity = UserIdentity(id=self._ids.new_id(), user_id=user.id, provider=IdentityProvider.PASSWORD,
                                    subject=f"moved-owner:{owner.id}", secret_hash=owner.password_hash,
                                    created_at=owner.created_at)
            for added in (await uow.users.add(user), await uow.identities.add(identity)):
                if not added.is_success:
                    return added.propagate()
            sessions = await uow.sessions.find(Filter.where(user_id=None))
            if not sessions.is_success:
                return sessions.propagate()
            for session in sessions.value:
                updated = await uow.sessions.update(dataclasses.replace(session, user_id=user.id))
                if not updated.is_success:
                    return updated.propagate()
            for removed in [await uow.owner.remove(o.id) for o in owners.value]:
                if not removed.is_success:
                    return removed.propagate()
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        _logger.info("owner_moved_to_user", extra={"fields": {"sessions": len(sessions.value)}})
        return Result.ok(True)

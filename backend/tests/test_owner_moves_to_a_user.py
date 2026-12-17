"""DL-173: an instance set up before user accounts starts with its owner moved to a user: the same password hash in
a password identity, and the open session still logged in. The owner had no email; with the same password it adds
one in Settings and logs in by email from then on."""
from __future__ import annotations

import asyncio
import dataclasses

from app.domain.models.access import Owner
from app.domain.models.filter import Filter


async def _back_to_an_owner(container, password: str) -> None:
    """The store as an instance from before DL-173 holds it: an owner row, sessions without a user."""
    async with container.unit_of_work_factory.begin() as uow:
        [user] = (await uow.users.find(Filter.all())).value
        for identity in (await uow.identities.find(Filter.all())).value:
            await uow.identities.remove(identity.id)
        await uow.users.remove(user.id)
        await uow.owner.add(Owner(id=user.id, password_hash=container.platform.password_hasher.hash(password),
                                  created_at=user.created_at))
        for session in (await uow.sessions.find(Filter.all())).value:
            await uow.sessions.update(dataclasses.replace(session, user_id=None))
        await uow.commit()


def test_owner_moves_to_a_user(api):
    api.setup_owner()
    container = api.app.state.container
    asyncio.run(_back_to_an_owner(container, api.PASSWORD))

    assert asyncio.run(container.api.owner_to_user_move.run()).value is True
    assert asyncio.run(container.api.owner_to_user_move.run()).value is False   # once

    me = api.client.get("/api/me")                 # the open session survived the move
    assert me.status_code == 200 and me.json()["email"] is None
    added = api.client.patch("/api/me", json={"email": "moved@example.com", "current_password": api.PASSWORD})
    assert added.status_code == 200, added.text    # the same password still proves who it is
    assert api.login(api.new_client(), email="moved@example.com").status_code == 200

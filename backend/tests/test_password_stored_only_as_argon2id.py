"""DL-173, architecture.md §5: a password is stored only as an argon2id hash (salted) in its login identity; the
user row and the /api/me answer carry neither the password nor its hash."""
from __future__ import annotations

import asyncio
import json

from app.domain.models.filter import Filter


async def _rows(container):
    async with container.unit_of_work_factory.read() as uow:
        return (await uow.users.find(Filter.all())).value, (await uow.identities.find(Filter.all())).value


def test_password_stored_only_as_argon2id(api):
    api.setup_owner()
    users, identities = asyncio.run(_rows(api.app.state.container))

    [identity] = identities
    assert identity.secret_hash.startswith("$argon2id$") and api.PASSWORD not in identity.secret_hash
    assert api.PASSWORD not in json.dumps(api.app.state.container.codec.to_dict(users[0]), default=str)
    me = api.client.get("/api/me")
    assert me.status_code == 200 and me.json()["email"] == api.EMAIL
    assert "argon2" not in me.text and api.PASSWORD not in me.text

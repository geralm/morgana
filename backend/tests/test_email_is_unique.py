"""DL-173: one email is one user, whatever its letter case; a second user with the same email is refused."""
from __future__ import annotations

import asyncio


async def _add_user(container, email: str):
    users = container.api.users
    prepared = await users.prepare(email, "another password 1")
    async with container.unit_of_work_factory.begin() as uow:
        added = await users.add(uow, *prepared.value)
        if added.is_success:
            await uow.commit()
        return added


def test_email_is_unique(api):
    api.setup_owner()

    refused = asyncio.run(_add_user(api.app.state.container, "OWNER@example.com"))

    assert not refused.is_success and refused.error_details.code == "email_taken"
    assert asyncio.run(_add_user(api.app.state.container, "second@example.com")).is_success

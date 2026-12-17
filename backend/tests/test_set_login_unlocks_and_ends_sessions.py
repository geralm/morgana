"""DL-173: `set-login` is the way back in for whoever runs the server: it sets the email and a new password, and
every open session ends."""
from __future__ import annotations

import asyncio

from app.devtools.login_setter import LoginSetter

NEW_PASSWORD = "brand new pass 9"


def test_set_login_unlocks_and_ends_sessions(api):
    api.setup_owner()
    assert api.client.get("/api/me").status_code == 200

    done = asyncio.run(LoginSetter(ask=lambda _: "back@example.com", ask_secret=lambda _: NEW_PASSWORD)
                       .run(api.app.state.container, None))

    assert done.is_success and done.value == {"email": "back@example.com", "sessions_ended": 1}
    assert api.client.get("/api/me").status_code == 401
    assert api.login(api.new_client()).status_code == 401
    assert api.login(api.new_client(), NEW_PASSWORD, "back@example.com").status_code == 200

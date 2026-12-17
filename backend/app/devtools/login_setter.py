from __future__ import annotations

import getpass
import logging
from collections.abc import Callable
from typing import Any

from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app")


class LoginSetter:
    """`python -m app.devtools set-login` (DL-173): the way back in for whoever runs the server. Sets the one user's
    email and a new password, then ends every session. The password is typed at a prompt, twice, never passed as an
    argument (it would stay in the shell history). Logs one line without the email or the password (AD-21)."""

    def __init__(self, ask: Callable[[str], str] = input, ask_secret: Callable[[str], str] = getpass.getpass) -> None:
        self._ask = ask
        self._ask_secret = ask_secret

    async def run(self, container: Any, email: str | None) -> Result[dict[str, Any], ErrorDetail]:
        moved = await container.api.owner_to_user_move.run()   # an instance never started since DL-173
        if not moved.is_success:
            return moved.propagate()
        user = await container.api.users.only_user()
        if not user.is_success:
            return user.propagate()
        if user.value is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("no_user", "No user yet: finish setup in the app."))
        address = email or self._ask(f"Email{f' [{user.value.email}]' if user.value.email else ''}: ").strip()
        address = address or (user.value.email or "")
        password = self._ask_secret("New password: ")
        if password != self._ask_secret("Again: "):
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("mismatch", "The passwords differ."))
        changed = await container.api.users.set_login(user.value.id, address, password)
        if not changed.is_success:
            return changed.propagate()
        ended = await container.api.auth.end_all(user.value.id)
        if not ended.is_success:
            return ended.propagate()
        _logger.info("login_set", extra={"fields": {"sessions_ended": ended.value}})
        return Result.ok({"email": changed.value.email, "sessions_ended": ended.value})

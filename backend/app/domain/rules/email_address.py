from __future__ import annotations

import re

from app.shared.result import ErrorDetail, ErrorType, Result


class EmailAddress:
    """An email as a login name (DL-173): trimmed and lowercased, so one address is one user whatever its case.
    The shape check only refuses what cannot be an address; whether it receives mail is not checked."""

    MAX_LENGTH = 254
    _SHAPE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    def parse(self, text: str) -> Result[str, ErrorDetail]:
        email = text.strip().lower()
        if len(email) > self.MAX_LENGTH or not self._SHAPE.match(email):
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "Enter a valid email address.", {"fields": {"email": "invalid"}}))
        return Result.ok(email)

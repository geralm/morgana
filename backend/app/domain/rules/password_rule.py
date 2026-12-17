from __future__ import annotations

from app.shared.result import ErrorDetail, ErrorType, Result


class PasswordRule:
    """What a new password must be (architecture.md §5): at least 8 characters, not only spaces."""

    MIN_LENGTH = 8

    def check(self, password: str, field: str = "password") -> Result[None, ErrorDetail]:
        if len(password) < self.MIN_LENGTH or not password.strip():
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", f"The password needs at least {self.MIN_LENGTH} characters.",
                {"fields": {field: "too_short"}}))
        return Result.ok(None)

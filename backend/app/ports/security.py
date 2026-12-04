from __future__ import annotations

from typing import Protocol


class IPasswordHasher(Protocol):
    """Owner password hashing (architecture.md §4: argon2). CPU-bound: callers run it off the event loop."""

    def hash(self, password: str) -> str: ...

    def verify(self, password_hash: str, password: str) -> bool:
        """False for a wrong password or an unreadable hash; never raises for those."""
        ...

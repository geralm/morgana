from __future__ import annotations

from typing import Protocol

from app.shared.result import ErrorDetail, Result


class ISecretStore(Protocol):
    """API keys and other credentials, encrypted at rest (ports.md "Secrets", AD-10).

    `get` is for the backend only. The API uses `masked` ("sk-…a1b2"), so a key never reaches the browser.
    """

    async def set(self, name: str, value: str) -> Result[None, ErrorDetail]: ...

    async def get(self, name: str) -> Result[str | None, ErrorDetail]: ...

    async def masked(self, name: str) -> Result[str | None, ErrorDetail]: ...

    async def delete(self, name: str) -> Result[None, ErrorDetail]: ...

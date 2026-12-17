from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from cryptography.fernet import InvalidToken

from app.adapters.secrets.secret_key_file import SecretKeyFile
from app.shared.result import ErrorDetail, ErrorType, Result


class FileSecretStore:
    """`ISecretStore` (ports.md, AD-10): every secret in one Fernet-encrypted JSON file, `<data>/secrets.enc`.

    Values are never logged. `masked` keeps the first 3 and last 4 characters of long values
    ("sk-…a1b2"); short values are fully hidden.
    """

    MASK = "…"
    HIDDEN = "••••"

    def __init__(self, path: Path, key: SecretKeyFile) -> None:
        self._path = path
        self._key = key
        self._lock = asyncio.Lock()

    async def set(self, name: str, value: str) -> Result[None, ErrorDetail]:
        async with self._lock:
            secrets = await self._read()
            if not secrets.is_success:
                return secrets.propagate()
            secrets.value[name] = value
            return await self._write(secrets.value)

    async def get(self, name: str) -> Result[str | None, ErrorDetail]:
        async with self._lock:
            secrets = await self._read()
        return secrets if not secrets.is_success else Result.ok(secrets.value.get(name))

    async def masked(self, name: str) -> Result[str | None, ErrorDetail]:
        value = await self.get(name)
        if not value.is_success or value.value is None:
            return value
        secret = value.value
        # DL-147: first 3 and last 5 characters; a key shorter than 16 is fully hidden (at least half stays hidden)
        return Result.ok(secret[:3] + self.MASK + secret[-5:] if len(secret) >= 16 else self.HIDDEN)

    async def delete(self, name: str) -> Result[None, ErrorDetail]:
        async with self._lock:
            secrets = await self._read()
            if not secrets.is_success:
                return secrets.propagate()
            if secrets.value.pop(name, None) is None:
                return Result.ok(None)
            return await self._write(secrets.value)

    async def _read(self) -> Result[dict[str, str], ErrorDetail]:
        fernet = self._key.fernet()
        if not fernet.is_success:
            return fernet.propagate()
        try:
            token = await asyncio.to_thread(self._path.read_bytes)
        except FileNotFoundError:
            return Result.ok({})
        except OSError:
            return self._failure()
        try:
            data = json.loads(fernet.value.decrypt(token))
        except (InvalidToken, ValueError):
            return self._failure()
        return Result.ok({str(k): str(v) for k, v in data.items()})

    async def _write(self, secrets: dict[str, str]) -> Result[None, ErrorDetail]:
        fernet = self._key.fernet()
        if not fernet.is_success:
            return fernet.propagate()
        token = fernet.value.encrypt(json.dumps(secrets).encode())
        try:
            await asyncio.to_thread(self._replace, token)
        except OSError:
            return self._failure()
        return Result.ok(None)

    def _replace(self, token: bytes) -> None:
        temporary = self._path.with_name(self._path.name + ".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(token)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self._path)

    @staticmethod
    def _failure() -> Result:  # type: ignore[type-arg]
        return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("secret_store_failure", "The secret store failed."))

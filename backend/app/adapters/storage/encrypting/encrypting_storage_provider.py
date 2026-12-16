from __future__ import annotations

import asyncio

from cryptography.fernet import InvalidToken

from app.adapters.secrets.secret_key_file import SecretKeyFile
from app.ports.storage import IStorageProvider
from app.shared.result import ErrorDetail, ErrorType, Result


class EncryptingStorageProvider:
    """`IStorageProvider` decorator: files are encrypted before they reach the inner store (NFR-6, DL-14).

    Uses the instance key (`SecretKeyFile`). Originals stay byte-identical after decryption (rule 5).
    """

    def __init__(self, inner: IStorageProvider, key: SecretKeyFile) -> None:
        self._inner = inner
        self._key = key

    async def put(self, key: str, data: bytes, mime_type: str) -> Result[None, ErrorDetail]:
        fernet = self._key.fernet()
        if not fernet.is_success:
            return fernet.propagate()
        token = await asyncio.to_thread(fernet.value.encrypt, data)
        return await self._inner.put(key, token, mime_type)

    async def get(self, key: str) -> Result[bytes, ErrorDetail]:
        fernet = self._key.fernet()
        if not fernet.is_success:
            return fernet.propagate()
        stored = await self._inner.get(key)
        if not stored.is_success:
            return stored.propagate()
        try:
            return Result.ok(await asyncio.to_thread(fernet.value.decrypt, stored.value))
        except InvalidToken:
            return Result.fail(ErrorType.DATABASE_ERROR, ErrorDetail("storage_failure", "File storage failed."))

    async def delete(self, key: str) -> Result[None, ErrorDetail]:
        return await self._inner.delete(key)

    async def exists(self, key: str) -> Result[bool, ErrorDetail]:
        return await self._inner.exists(key)

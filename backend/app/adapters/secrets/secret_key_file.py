from __future__ import annotations

import base64
import os
import threading
from pathlib import Path

from cryptography.fernet import Fernet

from app.shared.result import ErrorDetail, ErrorType, Result


class SecretKeyFile:
    """The instance key (architecture.md §4): 32 random bytes in `<keys>/secret.key`, mode 0600 (DL-162).

    Created at first start, then only read. Shared by the secret store and file encryption (DL-14).
    Losing this file makes the secrets and stored documents unreadable: back up the `keys` volume, kept apart
    from the `data` and `files` volumes.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._fernet: Fernet | None = None
        self._lock = threading.Lock()

    def fernet(self) -> Result[Fernet, ErrorDetail]:
        with self._lock:
            if self._fernet is None:
                try:
                    self._fernet = Fernet(self._load_or_create())
                except (OSError, ValueError):
                    return Result.fail(ErrorType.INTERNAL_ERROR,
                                       ErrorDetail("secret_key_unavailable", "The instance key cannot be read."))
            return Result.ok(self._fernet)

    def _load_or_create(self) -> bytes:
        try:
            raw = self._path.read_bytes()
        except FileNotFoundError:
            raw = self._create()
        key = raw.strip()
        if len(base64.urlsafe_b64decode(key)) != 32:
            raise ValueError("bad key length")
        return key

    def _create(self) -> bytes:
        key = Fernet.generate_key()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # O_EXCL: never overwrite a key that appeared meanwhile; 0600 from the first byte.
        descriptor = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(key)
            handle.flush()
            os.fsync(handle.fileno())
        return key

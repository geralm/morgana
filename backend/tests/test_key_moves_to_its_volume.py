"""DL-162: an instance set up with the key in the data folder moves it to the keys folder at the next start, once:
the copy matches byte for byte, the data folder no longer holds it, and stored files and saved secrets still open.
Two different keys stop the start and both are kept. Real container and stores."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

from app.config.bootstrap_config import BootstrapConfig
from app.main import Container

DOCUMENT = b"%PDF-1.4 receipt"


def _container(root: Path, keys: Path) -> Container:
    config = BootstrapConfig.from_env({"APP_DATA_DIR": str(root / "data"), "APP_FILES_DIR": str(root / "files"),
                                       "APP_KEYS_DIR": str(keys)})
    return Container(config.value)


def _set_up_with_the_key_in_data(root: Path) -> bytes:
    """An instance as set up before DL-162: its key in the data folder."""
    (root / "data").mkdir()
    old = _container(root, keys=root / "data")
    assert old.secret_key.fernet().is_success   # creates the key there (no start: one process holds the lock)
    assert asyncio.run(old.storage.put("documents/receipt.pdf", DOCUMENT, "application/pdf")).is_success
    assert asyncio.run(old.secrets.set("agent_api_key", "sk-test-0123456789abcdef")).is_success
    return (root / "data" / "secret.key").read_bytes()


def test_key_moves_to_its_volume(tmp_path: Path) -> None:
    key = _set_up_with_the_key_in_data(tmp_path)

    moved = _container(tmp_path, keys=tmp_path / "keys")
    assert moved.start().is_success
    assert (tmp_path / "keys" / "secret.key").read_bytes() == key
    if os.name == "posix":   # Windows has no mode bits: the key is private through the user profile's permissions
        assert (tmp_path / "keys" / "secret.key").stat().st_mode & 0o777 == 0o600
    assert not (tmp_path / "data" / "secret.key").exists()
    assert asyncio.run(moved.storage.get("documents/receipt.pdf")).value == DOCUMENT
    assert asyncio.run(moved.secrets.get("agent_api_key")).value == "sk-test-0123456789abcdef"

    again = _container(tmp_path, keys=tmp_path / "keys")   # the next start: nothing left to move
    assert again.secret_key_move.run().value is False
    assert again.secret_key.fernet().is_success
    assert (tmp_path / "keys" / "secret.key").read_bytes() == key


def test_two_different_keys_stop_the_start(tmp_path: Path) -> None:
    key = _set_up_with_the_key_in_data(tmp_path)
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "secret.key").write_bytes(b"another key")

    started = _container(tmp_path, keys=tmp_path / "keys").start()

    assert not started.is_success and started.error_details.code == "secret_key_conflict"
    assert (tmp_path / "data" / "secret.key").read_bytes() == key
    assert (tmp_path / "keys" / "secret.key").read_bytes() == b"another key"

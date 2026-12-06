"""DL-157: a backup is checked whole before anything changes. Not a backup, a newer format, a missing table, an
invalid row, a file whose bytes differ from its fingerprint, or a file placed outside the files area: each is refused
with its reason, and the data stays exactly as it was. Real app over HTTP."""
from __future__ import annotations

import json

import pytest

from backup_fixture import BackupFixture

DAMAGE = {
    "backup_incomplete": lambda name, data: None if name == "data/item.jsonl" else data,
    "backup_damaged": lambda name, data: data.replace(b'"amount_minor": ', b'"amount_minor": "x", "_": ', 1)
    if name == "data/movement.jsonl" else data,
    "backup_newer": lambda name, data: json.dumps({**json.loads(data), "version": 99}).encode()
    if name == "manifest.json" else data,
    "file_changed": lambda name, data: data + b"x" if name.startswith("files/") else data,
    "outside_files": lambda name, data: data.replace(b'"storage_key": "documents/', b'"storage_key": "../../x/')
    if name in ("manifest.json", "data/document.jsonl") else data,
}
EXPECTED = {"file_changed": ("backup_incomplete", "backup_damaged"), "outside_files": ("backup_damaged",)}


@pytest.mark.parametrize("damage", DAMAGE)
def test_damaged_backup_changes_nothing(api, damage):
    api.setup_owner("sqlite")
    instance = BackupFixture(api)
    instance.fill()
    backup = instance.backup()
    instance.add("LATER")
    before = instance.state()

    refused = instance.prepare(BackupFixture.rezip(backup, DAMAGE[damage]))
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] in EXPECTED.get(damage, (damage,))
    assert instance.state() == before


def test_a_file_that_is_not_a_backup_is_refused(api):
    api.setup_owner("csv")
    instance = BackupFixture(api)
    instance.fill()
    before = instance.state()
    refused = instance.prepare(b"not a zip at all")
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "not_a_backup")
    assert instance.state() == before

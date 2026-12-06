"""DL-157, NFR-7: a backup brings back the exact state: every stored row (history included, so undo works), every
original file byte for byte (encrypted again with the new instance's key) and the data version. At first setup on a
new instance it goes into either store, with a new password; from Settings it replaces the current data and keeps the
owner's login. Real app over HTTP."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backup_fixture import BackupFixture
from conftest import ApiHarness

NEW_PASSWORD = "brand new pass 7"


@pytest.mark.parametrize("source,target", [("csv", "sqlite"), ("sqlite", "csv")])
def test_restore_at_setup_on_a_new_instance(api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source, target):
    api.setup_owner(source)
    old = BackupFixture(api)
    old.fill()
    backup, state, files = old.backup(), old.state(), old.served_files()

    (tmp_path / "new").mkdir()
    new_api = ApiHarness(tmp_path / "new", monkeypatch)   # another data folder, another secret key
    restored = new_api.client.post("/api/setup/restore", data={"password": NEW_PASSWORD, "persistence": target},
                                   files={"file": ("backup.zip", backup, "application/zip")})
    assert restored.status_code == 201, restored.text
    new = BackupFixture(new_api)
    assert new.state() == state                    # every row, every file fingerprint, the data version
    assert new.served_files() == files             # the originals, readable with the new key

    assert new_api.login(new_api.new_client(), NEW_PASSWORD).status_code == 200
    assert new_api.login(new_api.new_client()).status_code == 401          # the old password is not in backups
    again = new_api.client.post("/api/setup/restore", data={"password": NEW_PASSWORD, "persistence": target},
                                files={"file": ("backup.zip", backup, "application/zip")})
    assert again.status_code == 409                # only before setup

    audit = [json.loads(line) for line in state[0]["data/audit_entry.jsonl"].decode().splitlines()]
    [made] = {a["operation_group_id"] for a in audit if a["record_type"] == "equivalence_group"}
    undone = new_api.client.post(f"/api/undo/groups/{made}")   # the product group made before the backup,
    assert undone.status_code == 200, undone.text              # undone after it
    assert new_api.client.get("/api/equivalences").json()["groups"] == []


@pytest.mark.parametrize("persistence", ["csv", "sqlite"])
def test_restore_from_settings_replaces_current_data(api, persistence):
    api.setup_owner(persistence)
    instance = BackupFixture(api)
    instance.fill()
    backup, state = instance.backup(), instance.state()
    instance.add("LATER")

    prepared = instance.prepare(backup)
    assert prepared.status_code == 200, prepared.text
    preview = prepared.json()
    assert preview["backup"] == {"movements": 3, "documents": 2, "messages": 0, "files": 2}
    assert preview["current"]["movements"] == 4

    confirm = f"/api/restore/{preview['id']}/confirm"
    assert instance.client.post(confirm, json={"confirm": "RESTORE"}).status_code == 200
    assert instance.state() == state               # the later movement is gone, the rest exactly as backed up
    assert instance.client.get("/api/movements").status_code == 200   # still logged in
    assert instance.client.post(confirm, json={"confirm": "RESTORE"}).status_code == 409   # used once

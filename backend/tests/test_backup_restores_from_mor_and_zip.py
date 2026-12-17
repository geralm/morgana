"""DL-171, DL-157: a backup downloads as `morgana-backup-<date>.mor`, and restore takes it by its content, whether
the file is named .mor or .zip (a backup made before .mor existed). Real app over HTTP."""
from __future__ import annotations

import re

from backup_fixture import BackupFixture


def test_backup_restores_from_mor_and_zip(api):
    api.setup_owner()
    instance = BackupFixture(api)
    instance.fill()
    downloaded = instance.client.get("/api/full-export")
    assert downloaded.status_code == 200
    assert re.search(r'filename="morgana-backup-\d{4}-\d{2}-\d{2}\.mor"', downloaded.headers["content-disposition"])
    backup, state = downloaded.content, instance.state()

    for name, media_type in (("morgana-backup.mor", "application/octet-stream"), ("old-backup.zip", "application/zip")):
        instance.add(f"LATER {name}")
        prepared = instance.client.post("/api/restore/prepare", files={"file": (name, backup, media_type)})
        assert prepared.status_code == 200, prepared.text
        confirm = f"/api/restore/{prepared.json()['id']}/confirm"
        assert instance.client.post(confirm, json={"confirm": "RESTORE"}).status_code == 200
        assert instance.state() == state            # exactly as backed up, the later movement gone

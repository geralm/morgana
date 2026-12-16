"""DL-157: a restore from Settings sets the current data aside and deletes it only once the backup is fully written.
When writing fails (here: storage refuses a file), the previous data and files come back as they were, nothing is
left aside, and the same backup can then be restored. The word must be typed exactly (RESTORE / RESTAURAR). Real app
over HTTP; storage is a stand-in only for the failing attempt."""
from __future__ import annotations

from typing import Any

from backup_fixture import BackupFixture

from app.shared.result import ErrorDetail, ErrorType, Result


class RefusingStorage:
    async def put(self, *args: Any) -> Result[None, ErrorDetail]:
        return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("storage_failure", "The disk is full."))


def test_failed_restore_keeps_previous_data(api, tmp_path):
    api.setup_owner("sqlite")
    instance = BackupFixture(api)
    instance.fill()
    backup, backed_up = instance.backup(), instance.state()
    instance.add("LATER")
    before, files = instance.state(), instance.served_files()
    restore = instance.container.backup_restore

    preview = instance.prepare(backup).json()
    confirm = f"/api/restore/{preview['id']}/confirm"
    wrong = instance.client.post(confirm, json={"confirm": "restore"})
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (422, "confirmation_mismatch")

    real = restore._storage
    restore._storage = RefusingStorage()
    failed = instance.client.post(confirm, json={"confirm": "RESTAURAR"})
    restore._storage = real
    assert (failed.status_code, failed.json()["error"]["code"]) == (500, "storage_failure")
    assert instance.state() == before                         # the previous data is back
    assert instance.served_files() == files                   # and its files
    assert not list(tmp_path.rglob(".previous"))               # nothing left aside

    assert instance.client.post(confirm, json={"confirm": "RESTAURAR"}).status_code == 200
    assert instance.state() == backed_up

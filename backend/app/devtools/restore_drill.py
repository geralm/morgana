from __future__ import annotations

import io
import json
import secrets
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from app.application.export.full_export import FullExport
from app.config.bootstrap_config import BootstrapConfig
from app.main import Container
from app.shared.result import ErrorDetail, ErrorType, Result


class RestoreDrill:
    """Proves a real backup restores (DL-157, DL-168): restores it into temporary folders, exports the result again
    and compares the two, table by table and file by file.

    Never opens the live store: the instance it builds lives in a temporary folder with its own key, and is deleted
    at the end. The report holds names and counts only, no row content (AD-21).
    `dropped_fields` lists fields the backup has and this version no longer stores (e.g. a removed setting).
    """

    async def run(self, backup: Path) -> Result[dict[str, Any], ErrorDetail]:
        if not backup.is_file():
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "The backup file does not exist."))
        with tempfile.TemporaryDirectory(prefix="restore-drill-") as folder:
            root = Path(folder)
            container = Container(BootstrapConfig.from_env({
                "APP_DATA_DIR": str(root / "data"), "APP_FILES_DIR": str(root / "files"),
                "APP_KEYS_DIR": str(root / "keys")}).value)
            started = container.start()
            if not started.is_success:
                return started.propagate()
            restored = await container.backup_restore.at_setup(
                lambda: backup.open("rb"), secrets.token_urlsafe(16), container.setup.is_complete)
            if not restored.is_success:
                return restored.propagate()
            again = io.BytesIO()
            exported = await FullExport(container.unit_of_work_factory, container.storage, container.codec,
                                        container.clock).write(again)
            if not exported.is_success:
                return exported.propagate()
        with zipfile.ZipFile(backup) as before, zipfile.ZipFile(again) as after:
            return Result.ok(self._compare(before, after))

    def _compare(self, before: zipfile.ZipFile, after: zipfile.ZipFile) -> dict[str, Any]:
        tables: dict[str, dict[str, Any]] = {}
        dropped: dict[str, list[str]] = {}
        for name in sorted(n for n in before.namelist() if n.startswith("data/") and n.endswith(".jsonl")):
            table = name.removeprefix("data/").removesuffix(".jsonl")
            old = self._rows(before, name)
            new = self._rows(after, name) if name in after.namelist() else []
            gone = sorted({k for o in old for k in o} - {k for n in new for k in n}) if new else []
            if gone:
                dropped[table] = gone
                old = [{k: v for k, v in o.items() if k not in gone} for o in old]
            tables[table] = {"backup": len(old), "restored": len(new), "same": old == new}
        files_before, files_after = self._files(before), self._files(after)
        return {
            "passed": all(t["same"] for t in tables.values()) and files_before == files_after,
            "tables": tables,
            "files": {"backup": len(files_before), "restored": len(files_after), "same": files_before == files_after},
            "dropped_fields": dropped,
        }

    @staticmethod
    def _rows(archive: zipfile.ZipFile, name: str) -> list[dict[str, Any]]:
        rows = [json.loads(line) for line in archive.read(name).decode("utf-8").splitlines() if line]
        return sorted(rows, key=lambda r: json.dumps(r, sort_keys=True))

    @staticmethod
    def _files(archive: zipfile.ZipFile) -> list[tuple[str, str]]:
        manifest = json.loads(archive.read("manifest.json"))
        return sorted((f["document_id"], f.get("sha256", "missing")) for f in manifest.get("files", []))

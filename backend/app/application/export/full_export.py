from __future__ import annotations

import csv
import dataclasses
import hashlib
import io
import json
import zipfile
from typing import IO, Any

from app.application.export.backup_tables import BackupTables
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.storage import IStorageProvider
from app.shared.clock import Clock
from app.shared.dataclass_codec import DataclassCodec
from app.shared.result import ErrorDetail, Result


class FullExport:
    """All the owner's data in one zip that is also a full backup (NFR-7, FR-DEL-5, DL-152, DL-157):
    - `<table>.csv`: one readable CSV per table;
    - `data/<table>.jsonl`: every row exactly as stored, one JSON object per line, for the restore;
    - `files/<document id>/<name>`: the original files, decrypted;
    - `manifest.json`: format and version, row counts, and each file's storage key, size and SHA-256;
    - `README.txt`: what is where.
    Left out: the password hash and sessions; API keys are never in the tables (AD-10). Read-only."""

    def __init__(self, units: IUnitOfWorkFactory, storage: IStorageProvider, codec: DataclassCodec, clock: Clock) -> None:
        self._units = units
        self._storage = storage
        self._codec = codec
        self._clock = clock

    async def write(self, out: IO[bytes]) -> Result[dict[str, int], ErrorDetail]:
        rows: dict[str, list[Any]] = {}
        async with self._units.read() as uow:   # one consistent read of every table
            for table in BackupTables.ALL:
                repository = getattr(uow, table.attribute)
                if table.single:
                    found = await repository.get()
                    if not found.is_success:
                        return found.propagate()
                    rows[table.name] = [found.value] if found.value is not None else []
                else:
                    found = await repository.find(Filter.all())
                    if not found.is_success:
                        return found.propagate()
                    rows[table.name] = found.value
        files: list[dict[str, Any]] = []
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            columns: dict[str, list[str]] = {}
            for name, table_rows in rows.items():
                plain = [self._codec.to_dict(row) for row in table_rows]
                archive.writestr(f"{name}.csv", self._csv(plain))
                archive.writestr(f"data/{name}.jsonl", "".join(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n"
                                                              for p in plain))
                columns[name] = [f.name for f in dataclasses.fields(table_rows[0])] if table_rows else []
            for document in rows["document"]:
                if not document.storage_key:
                    continue
                data = await self._storage.get(document.storage_key)
                if not data.is_success:   # already gone from storage: the backup says so instead of failing
                    files.append({"document_id": document.id, "storage_key": document.storage_key, "missing": True})
                    continue
                path = f"files/{document.id}/{self._safe(document.filename or document.id)}"
                archive.writestr(path, data.value)
                files.append({"document_id": document.id, "storage_key": document.storage_key, "path": path,
                              "mime_type": document.mime_type or "application/octet-stream",
                              "size": len(data.value), "sha256": hashlib.sha256(data.value).hexdigest()})
            meta = rows["meta"][0] if rows["meta"] else None
            archive.writestr("manifest.json", json.dumps({
                "format": BackupTables.FORMAT, "version": BackupTables.VERSION,
                "created_at": self._codec.to_plain(self._clock.now()),
                "data_version": meta.data_version if meta else 0,
                "tables": {name: len(table_rows) for name, table_rows in rows.items()}, "files": files},
                ensure_ascii=False, indent=1, sort_keys=True))
            archive.writestr("README.txt", self._readme(columns))
        return Result.ok({"tables": len(rows), "files": len(files)})

    def _csv(self, plain: list[dict[str, Any]]) -> str:
        if not plain:
            return ""
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(plain[0].keys()))
        writer.writeheader()
        for row in plain:
            writer.writerow({k: self._cell(v) for k, v in row.items()})
        return buffer.getvalue()

    @staticmethod
    def _cell(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return str(value)

    @staticmethod
    def _safe(filename: str) -> str:
        return "".join(c if c.isalnum() or c in "._- " else "_" for c in filename)[:120] or "file"

    @staticmethod
    def _readme(columns: dict[str, list[str]]) -> str:
        lines = ["Finance Assistant: full export and backup", "",
                 "Restore it in the app: at first setup choose 'Restore from a backup', or Settings > Backup and",
                 "restore. Keep this file safe: it holds your financial data and documents, unencrypted.", "",
                 "One CSV file per table (UTF-8, comma-separated, header row). Amounts are whole numbers in minor",
                 "units (cents): 1234 means 12.34. Empty cells are values that are not known. Structured values",
                 "are JSON text. data/ holds the same rows exactly as stored (used by the restore).",
                 "The original documents are in files/<document id>/, decrypted. manifest.json lists them.",
                 "Not included: the password, login sessions and API keys (enter them again after a restore).", "",
                 "Tables and their columns:"]
        for name, cols in columns.items():
            lines.append(f"- {name}.csv: {', '.join(cols) if cols else '(no rows)'}")
        return "\n".join(lines) + "\n"

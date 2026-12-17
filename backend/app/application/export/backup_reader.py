from __future__ import annotations

import hashlib
import json
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import IO, Any

from app.application.export.backup_tables import BackupTables
from app.shared.dataclass_codec import DataclassCodec
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class BackupFile:
    storage_key: str
    path: str           # member of the zip, as the manifest names it (never a path on disk)
    mime_type: str
    size: int
    sha256: str


@dataclass
class BackupContents:
    """A backup read and checked in full (DL-157): every row decoded into its record, every file's size and SHA-256
    verified. Nothing is replaced before this exists."""

    created_at: str | None
    rows: dict[str, list[Any]] = field(default_factory=dict)   # unit-of-work attribute → records
    files: list[BackupFile] = field(default_factory=list)

    def count(self, attribute: str) -> int:
        return len(self.rows.get(attribute, []))


class BackupReader:
    """Reads a backup zip made by `FullExport` and refuses it whole at the first problem: not a backup, a newer
    format, a missing or unreadable table, a row that is not a valid record, a duplicate id, or a file whose size or
    SHA-256 differs from the manifest. Size limits guard against oversized or crafted archives."""

    MAX_MEMBERS = 200_000
    MAX_TOTAL_BYTES = 8 * 1024**3       # uncompressed, all members
    MAX_TABLE_BYTES = 1024**3           # uncompressed, one table
    _CHUNK = 1024 * 1024

    def __init__(self, codec: DataclassCodec) -> None:
        self._codec = codec

    def read(self, opener: Callable[[], IO[bytes]]) -> Result[BackupContents, ErrorDetail]:
        try:
            with opener() as source, zipfile.ZipFile(source) as archive:
                return self._read(archive)
        except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, EOFError, RuntimeError, NotImplementedError):
            return self._refuse("not_a_backup", "This file is not a backup made by this app (not a readable zip).")

    def file_bytes(self, opener: Callable[[], IO[bytes]], file: BackupFile) -> Result[bytes, ErrorDetail]:
        """One original file, checked again against the manifest as it is read for the restore."""
        try:
            with opener() as source, zipfile.ZipFile(source) as archive:
                data = archive.read(file.path)
        except (zipfile.BadZipFile, KeyError, OSError, RuntimeError):
            return self._refuse("backup_file_unreadable", "A file in the backup can no longer be read.")
        if len(data) != file.size or hashlib.sha256(data).hexdigest() != file.sha256:
            return self._refuse("backup_file_changed", "A file in the backup does not match its fingerprint.")
        return Result.ok(data)

    def _read(self, archive: zipfile.ZipFile) -> Result[BackupContents, ErrorDetail]:
        members = {info.filename: info for info in archive.infolist()}
        if len(members) > self.MAX_MEMBERS or sum(i.file_size for i in members.values()) > self.MAX_TOTAL_BYTES:
            return self._refuse("backup_too_large", "This backup is larger than the app accepts.")
        if "manifest.json" not in members:
            return self._refuse("not_a_backup", "This zip is not a backup made by this app (no manifest).")
        try:
            manifest = json.loads(archive.read("manifest.json"))
        except ValueError:
            return self._refuse("not_a_backup", "The backup's manifest cannot be read.")
        if not isinstance(manifest, dict) or manifest.get("format") != BackupTables.FORMAT:
            return self._refuse("not_a_backup", "This zip is not a backup made by this app.")
        if not isinstance(manifest.get("version"), int) or manifest["version"] > BackupTables.VERSION:
            return self._refuse("backup_newer", "This backup was made by a newer version of the app. Update the app first.")
        contents = BackupContents(created_at=manifest.get("created_at") if isinstance(manifest.get("created_at"), str) else None)
        for table in BackupTables.ALL:
            if table.optional and f"data/{table.name}.jsonl" not in members:
                contents.rows[table.attribute] = []
                continue
            read = self._table(archive, members, table.name, table.entity, table.single)
            if not read.is_success:
                return read.propagate()
            contents.rows[table.attribute] = read.value
            expected = (manifest.get("tables") or {}).get(table.name)
            if expected is not None and expected != len(read.value):
                return self._refuse("backup_incomplete", f"The table {table.name} is incomplete in this backup.")
        documents = {d.storage_key for d in contents.rows["documents"] if d.storage_key}
        for entry in manifest.get("files") or []:
            if not isinstance(entry, dict) or entry.get("missing"):
                continue   # a file already missing when the backup was made: the restored state matches
            checked = self._file(archive, members, entry, documents)
            if not checked.is_success:
                return checked.propagate()
            contents.files.append(checked.value)
        return Result.ok(contents)

    def _table(self, archive: zipfile.ZipFile, members: dict[str, zipfile.ZipInfo], name: str, entity: type,
               single: bool) -> Result[list[Any], ErrorDetail]:
        info = members.get(f"data/{name}.jsonl")
        if info is None:
            return self._refuse("backup_incomplete", f"The table {name} is missing from this backup.")
        if info.file_size > self.MAX_TABLE_BYTES:
            return self._refuse("backup_too_large", f"The table {name} is larger than the app accepts.")
        records: list[Any] = []
        ids: set[str] = set()
        try:
            lines = archive.read(info).decode("utf-8").splitlines()
        except (UnicodeDecodeError, zipfile.BadZipFile, RuntimeError):
            return self._refuse("backup_damaged", f"The table {name} cannot be read.")
        for number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                plain = json.loads(line)
            except ValueError:
                plain = None
            decoded = self._codec.from_dict(entity, plain) if isinstance(plain, dict) else None
            if decoded is None or not decoded.is_success:
                return self._refuse("backup_damaged", f"Row {number} of the table {name} is not valid.")
            record = decoded.value
            record_id = getattr(record, "id", None)
            if record_id is not None:
                if record_id in ids:
                    return self._refuse("backup_damaged", f"The table {name} repeats a record.")
                ids.add(record_id)
            records.append(record)
        if single and len(records) > 1:
            return self._refuse("backup_damaged", f"The table {name} has more than one row.")
        return Result.ok(records)

    def _file(self, archive: zipfile.ZipFile, members: dict[str, zipfile.ZipInfo], entry: dict[str, Any],
              documents: set[str]) -> Result[BackupFile, ErrorDetail]:
        try:
            file = BackupFile(str(entry["storage_key"]), str(entry["path"]), str(entry["mime_type"]), int(entry["size"]),
                              str(entry["sha256"]))
        except (KeyError, TypeError, ValueError):
            return self._refuse("backup_damaged", "The backup's list of files cannot be read.")
        if any(part.startswith(".") or not part for part in file.storage_key.split("/")):
            return self._refuse("backup_damaged", "The backup names a file in a place the app does not use.")
        info = members.get(file.path)
        if info is None or file.storage_key not in documents or info.file_size != file.size:
            return self._refuse("backup_incomplete", "A document's original file is missing from this backup.")
        digest = hashlib.sha256()
        with archive.open(info) as data:
            while chunk := data.read(self._CHUNK):
                digest.update(chunk)
        if digest.hexdigest() != file.sha256:
            return self._refuse("backup_damaged", "A document's original file in this backup is damaged.")
        return Result.ok(file)

    @staticmethod
    def _refuse(code: str, message: str) -> Result[Any, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(code, message))

from __future__ import annotations

import csv
import dataclasses
import io
import json
import zipfile
from typing import IO, Any

from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.storage import IStorageProvider
from app.shared.dataclass_codec import DataclassCodec
from app.shared.result import ErrorDetail, Result


class FullExport:
    """All the owner's data in one zip (NFR-7, FR-DEL-5, DL-152): one CSV per table, the original files decrypted
    under `files/`, and a README listing each table's columns. Left out: the password hash and sessions (`owner`,
    `session`); API keys are never in the tables (AD-10). Read-only: nothing is written."""

    # unit-of-work attribute → file name (the table's name in data-schema.md)
    TABLES = {"accounts": "account", "categories": "category", "documents": "document", "evidence": "evidence",
              "movements": "movement", "items": "item", "receipt_discounts": "receipt_discount", "links": "link",
              "item_tags": "item_tag", "movement_tags": "movement_tag", "equivalences": "equivalence_group",
              "equivalence_members": "equivalence_member", "hints": "hint", "review_items": "review_item",
              "unprocessed": "unprocessed_item", "plans": "plan", "audit": "audit_entry",
              "operation_groups": "operation_group", "messages": "conversation_message", "usage": "usage"}
    SINGLE = {"settings": "settings"}

    def __init__(self, units: IUnitOfWorkFactory, storage: IStorageProvider, codec: DataclassCodec) -> None:
        self._units = units
        self._storage = storage
        self._codec = codec

    async def write(self, out: IO[bytes]) -> Result[dict[str, int], ErrorDetail]:
        tables: dict[str, list[Any]] = {}
        async with self._units.read() as uow:
            for attribute, name in self.TABLES.items():
                found = await getattr(uow, attribute).find(Filter.all())
                if not found.is_success:
                    return found
                tables[name] = found.value
            for attribute, name in self.SINGLE.items():
                single = await getattr(uow, attribute).get()
                if not single.is_success:
                    return single
                tables[name] = [single.value] if single.value is not None else []
        files = 0
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            columns: dict[str, list[str]] = {}
            for name, rows in tables.items():
                archive.writestr(f"{name}.csv", self._csv(rows))
                columns[name] = [f.name for f in dataclasses.fields(rows[0])] if rows else []
            for document in tables["document"]:
                if not document.storage_key:
                    continue
                data = await self._storage.get(document.storage_key)
                if data.is_success:
                    archive.writestr(f"files/{document.id}/{self._safe(document.filename or document.id)}", data.value)
                    files += 1
            archive.writestr("README.txt", self._readme(columns))
        return Result.ok({"tables": len(tables), "files": files})

    def _csv(self, rows: list[Any]) -> str:
        if not rows:
            return ""
        buffer = io.StringIO()
        plain = [self._codec.to_dict(row) for row in rows]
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
        lines = ["Finance Assistant: full export", "",
                 "One CSV file per table (UTF-8, comma-separated, header row). Amounts are whole numbers in minor",
                 "units (cents): 1234 means 12.34. Empty cells are values that are not known. Structured values",
                 "are JSON text. The original documents are in files/<document id>/, decrypted.",
                 "Not included: the password and login sessions. API keys are never stored in these tables.", "",
                 "Tables and their columns:"]
        for name, cols in columns.items():
            lines.append(f"- {name}.csv: {', '.join(cols) if cols else '(no rows)'}")
        return "\n".join(lines) + "\n"

"""Shared by the backup tests (DL-157): an instance with movements, a product group and stored original files, and a
read of its exact state through the backup itself."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import zipfile
from typing import Any

from app.application.operations.commands.intake import RecordFileCommand
from app.application.operations.context import Context
from app.domain.models.enums import Actor, DocumentKind, TriggerType

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


class BackupFixture:
    def __init__(self, api: Any) -> None:
        self.api = api
        self.client = api.client
        self.container = api.app.state.container

    def fill(self) -> None:
        for i, shop in enumerate(["Mercadona", "Lidl", "Carrefour"]):
            done = self.client.post("/api/movements/product", json={
                "name": f"PRODUCT {i}", "price": f"{i + 1},50", "date": f"2026-11-0{i + 1}", "merchant": shop})
            assert done.status_code < 300, done.text
        assert self.client.post("/api/equivalences", json={"name": "Milk", "item_texts": ["PRODUCT 0"]}).status_code < 300
        for i in range(2):
            asyncio.run(self.store_file(PNG + bytes([i]) * 500, f"ticket {i}.png"))

    def add(self, name: str) -> None:
        done = self.client.post("/api/movements/product", json={
            "name": name, "price": "9,00", "date": "2026-11-20", "merchant": "Later shop"})
        assert done.status_code < 300, done.text

    async def store_file(self, data: bytes, filename: str) -> None:
        c = self.container
        document_id = c.id_generator.new_id()
        key = f"documents/2026/11/{document_id}.png"
        assert (await c.storage.put(key, data, "image/png")).is_success
        done = await c.operations.execute(RecordFileCommand(
            document_id=document_id, kind=DocumentKind.PHOTO, message_id="m", storage_key=key, mime_type="image/png",
            size_bytes=len(data), filename=filename, sha256=hashlib.sha256(data).hexdigest()),
            Context(Actor.SYSTEM, TriggerType.MESSAGE, "m"))
        assert done.is_success, done

    def backup(self) -> bytes:
        response = self.client.get("/api/full-export")
        assert response.status_code == 200
        return response.content

    def state(self) -> tuple[dict[str, bytes], list[tuple[str, str]], int]:
        """Every stored row (logins aside) and every file's fingerprint, as a backup made now reads them."""
        archive = zipfile.ZipFile(io.BytesIO(self.backup()))
        rows = {n: archive.read(n) for n in archive.namelist() if n.startswith("data/")}
        manifest = json.loads(archive.read("manifest.json"))
        return rows, sorted((f["storage_key"], f["sha256"]) for f in manifest["files"]), manifest["data_version"]

    def served_files(self) -> list[bytes]:
        archive = zipfile.ZipFile(io.BytesIO(self.backup()))
        documents = [json.loads(line) for line in archive.read("data/document.jsonl").decode().splitlines()]
        return sorted(self.client.get(f"/api/documents/{d['id']}/file").content for d in documents if d["storage_key"])

    def prepare(self, data: bytes) -> Any:
        return self.client.post("/api/restore/prepare", files={"file": ("backup.zip", data, "application/zip")})

    @staticmethod
    def rezip(data: bytes, change: Any) -> bytes:
        source, out = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
        with zipfile.ZipFile(out, "w") as archive:
            for name in source.namelist():
                changed = change(name, source.read(name))
                if changed is not None:
                    archive.writestr(name, changed)
        return out.getvalue()

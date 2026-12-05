"""FR-CAP-4, DL-96, DL-66: a non-financial photo registers nothing, its stored file is deleted and the document row
stays without it; it is not an unprocessed item. When the same bytes still belong to another document (sent before a
photo provider was set), the file is kept."""
from __future__ import annotations

from app.application.ingestion.incoming_file import IncomingFile
from app.domain.models.enums import Mode
from tests.conftest import Harness, StandIns

PHOTO = b"\xff\xd8\xff\xe0 a parking sign"


def test_non_financial_file_deleted(harness: Harness) -> None:
    harness.set_mode(Mode.AUTOMATIC)
    StandIns.install_ingestion(harness.container)
    storage = harness.container.storage

    outcome = harness.sync(harness.container.ingestion.run(IncomingFile("sign", "sign.jpg", "image/jpeg", PHOTO), "m1"))

    assert outcome.status == "not_registered"
    document = harness.get("documents", "sign")
    assert document is not None and document.storage_key is None
    assert harness.rows("movements") == []
    assert harness.sync(harness.container.unprocessed_queries.list()).value == []
    assert harness.sync(storage.exists("documents/2026/12/sign.jpg")).value is False   # stored there by _store


def test_non_financial_file_kept_while_shared(harness: Harness) -> None:
    harness.set_mode(Mode.AUTOMATIC)
    vision = StandIns.Vision(ready=False)
    StandIns.install_ingestion(harness.container, vision=vision)
    other = b"\xff\xd8\xff\xe0 another sign"

    harness.sync(harness.container.ingestion.run(IncomingFile("first", "sign.jpg", "image/jpeg", other), "m1"))
    key = harness.get("documents", "first").storage_key
    vision.ready = True
    harness.sync(harness.container.ingestion.run(IncomingFile("again", "sign.jpg", "image/jpeg", other), "m2"))

    assert harness.get("documents", "again").storage_key is None
    assert harness.get("documents", "first").storage_key == key
    assert harness.sync(harness.container.storage.get(key)).value == other

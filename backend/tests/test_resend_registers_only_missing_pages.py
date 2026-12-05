"""AC-10, FR-DUP-5, DL-93: sending the same PDF again after pages 9-12 failed reads and registers only pages 9-12;
the earlier items become `retried`; a third send registers nothing new."""
from __future__ import annotations

import re

from app.application.ingestion.incoming_file import IncomingFile
from app.domain.models.enums import Mode, UnprocessedStatus
from tests.conftest import Harness, StandIns

PDF = b"%PDF-1.4 twelve pages"


def test_resend_registers_only_missing_pages(harness: Harness) -> None:
    harness.set_mode(Mode.AUTOMATIC)
    extractor = StandIns.install_ingestion(harness.container, reader=StandIns.Reader({9, 10, 11, 12}))

    def send(doc: str):  # type: ignore[no-untyped-def]
        return harness.sync(harness.container.ingestion.run(IncomingFile(doc, "twelve.pdf", "application/pdf", PDF), doc))

    send("doc-1")
    second = send("doc-2")

    assert second.retried_pages == [9, 10, 11, 12]
    assert sorted(re.findall(r"SHOP (\d+)", extractor.texts[1]), key=int) == ["9", "10", "11", "12"]
    merchants = [m.merchant for m in harness.rows("movements")]
    assert sorted(merchants) == sorted(f"SHOP {n}" for n in range(1, 13))   # each page once
    assert {(i.document_id, i.status) for i in harness.rows("unprocessed")} == {("doc-1", UnprocessedStatus.RETRIED)}

    third = send("doc-3")
    assert third.status == "duplicate"
    assert len(harness.rows("movements")) == 12

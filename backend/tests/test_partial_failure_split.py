"""AC-10, FR-ERR-1, FR-ERR-3: a 12-page PDF whose pages 9-12 cannot be read registers pages 1-8, lists each failed
page in the unprocessed list with its reason, and the reply's notice names them in page order."""
from __future__ import annotations

from app.application.ingestion.incoming_file import IncomingFile
from app.domain.models.enums import Mode, ProcessingStatus, UnprocessedStatus
from tests.conftest import Harness, StandIns

PDF = b"%PDF-1.4 twelve pages"


def test_partial_failure_split(harness: Harness) -> None:
    harness.set_mode(Mode.AUTOMATIC)
    StandIns.install_ingestion(harness.container, reader=StandIns.Reader({9, 10, 11, 12}))

    outcome = harness.sync(harness.container.ingestion.run(IncomingFile("doc-1", "twelve.pdf", "application/pdf", PDF), "m1"))

    assert sorted(m.merchant for m in harness.rows("movements")) == sorted(f"SHOP {n}" for n in range(1, 9))
    items = sorted(harness.rows("unprocessed"), key=lambda i: int(i.part.removeprefix("page ")))
    assert [(i.document_id, i.part, i.reason_code, i.status) for i in items] == [
        ("doc-1", f"page {n}", "page_unreadable", UnprocessedStatus.OPEN) for n in (9, 10, 11, 12)]
    assert all(i.reason_text for i in items)
    assert harness.get("documents", "doc-1").processing_status is ProcessingStatus.PARTIAL
    assert outcome.movements == 8

    notice = harness.sync(harness.container.unprocessed_queries.notice(["doc-1"])).value
    assert [i["part"] for i in notice["items"]] == ["page 9", "page 10", "page 11", "page 12"]

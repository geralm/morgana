"""The Excel export holds the engine's records (FR-ANA-1, FR-ANA-9, DL-89): unread values stay empty with their
status (rule 4), and text that looks like a formula is stored as text, never as a formula."""
from __future__ import annotations

import io
import zipfile

from openpyxl import load_workbook

from app.application.operations.commands.movements import NewItem
from app.application.query.analysis_filters import AnalysisFilters
from app.domain.models.enums import MovementType, ValueStatus
from conftest import TODAY

C = ValueStatus.CONFIRMED


def test_export_has_the_engine_records_with_unread_values_empty_and_no_formulas(harness):
    harness.register(harness.OWNER, 250, merchant="=HYPERLINK(\"http://x\")", merchant_status=C,
                     items=[NewItem(original_text="=1+1", line_total_minor=250, line_total_status=C)])
    harness.register(harness.OWNER, None, merchant="Bar Pepe", merchant_status=C)          # amount unread
    harness.register(harness.OWNER, 90000, type=MovementType.INCOME, note="salary")
    expenses = AnalysisFilters(types=(MovementType.EXPENSE,))

    ref = harness.sync(harness.container.excel_exporter.export(None, None, expenses)).value
    listed = harness.sync(harness.container.query_engine.movements(None, None, expenses)).value
    data = harness.sync(harness.container.excel_exporter.read(ref.export_id)).value

    book = load_workbook(io.BytesIO(data), read_only=True)
    header, *rows = [list(r) for r in book["Movements"].iter_rows(values_only=True)]
    col = {name: i for i, name in enumerate(header)}
    assert sorted(r[col["Movement id"]] for r in rows) == sorted(m["id"] for m in listed.rows)
    assert (ref.movements, ref.products, ref.with_pending, ref.data_version) == (2, 1, 1, listed.data_version)
    unread = next(r for r in rows if r[col["Merchant"]] == "Bar Pepe")
    assert (unread[col["Amount"]], unread[col["Amount status"]]) == (None, "pending")

    sheets = zipfile.ZipFile(io.BytesIO(data))
    xml = "".join(sheets.read(n).decode() for n in sheets.namelist() if n.startswith("xl/worksheets/"))
    assert "<f>" not in xml and "<f " not in xml                                      # no formula anywhere
    assert "=HYPERLINK" in xml or "=HYPERLINK" in "".join(
        sheets.read(n).decode() for n in sheets.namelist() if "sharedStrings" in n)

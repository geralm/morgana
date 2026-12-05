from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from app.ports.export import ISpreadsheetWriter, Sheet
from app.shared.result import ErrorDetail, ErrorType, Result


class OpenpyxlWriter(ISpreadsheetWriter):
    """xlsx with openpyxl (operations.md §8). Values only, never formulas: text that starts with "=" (a product
    name read from a receipt, say) is stored as text so a spreadsheet never runs it (DL-89)."""

    def write(self, sheets: list[Sheet]) -> Result[bytes, ErrorDetail]:
        try:
            book = Workbook(write_only=True)
            for sheet in sheets:
                ws = book.create_sheet(title=sheet.name[:31])
                ws.append(sheet.header)
                for row in sheet.rows:
                    ws.append([self._cell(ws, value, sheet.number_formats.get(i)) for i, value in enumerate(row)])
            out = io.BytesIO()
            book.save(out)
            return Result.ok(out.getvalue())
        except Exception:   # an adapter never lets a library exception cross its port (rule 14)
            return Result.fail(ErrorType.INTERNAL_ERROR, ErrorDetail("export_failed", "The spreadsheet could not be written."))

    @staticmethod
    def _cell(ws, value, number_format):  # type: ignore[no-untyped-def]
        cell = WriteOnlyCell(ws, value=value)
        if isinstance(value, str) and value.startswith("="):
            cell.data_type = "s"
        if number_format and value is not None:
            cell.number_format = number_format
        return cell

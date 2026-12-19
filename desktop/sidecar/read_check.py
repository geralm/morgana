"""Reads sample-receipt.pdf with the frozen backend's document reader (DL-181): the models, the native libraries
and the modules PyInstaller had to find all load. Run by smoke.py inside the frozen app:

    morgana-backend --sandbox read_check.py      (MORGANA_READ_CHECK_PDF: the PDF's path)

Prints one JSON line: {"ok": true} or {"ok": false, "detail": "..."}.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from app.adapters.parser.docingest.docingest_parser import DocingestParser


class FixedLanguage:
    """The OCR language without an instance's settings."""

    async def current(self) -> str:
        return "spa"


class ReadCheck:
    EXPECTED = ("MORGANA SMOKE CHECK", "TOTAL 5.75 EUR")

    async def run(self) -> dict[str, object]:
        parser = DocingestParser(Path(sys._MEIPASS) / "models", FixedLanguage())  # type: ignore[attr-defined]
        started = await parser.start()
        if not started.is_success:
            return {"ok": False, "detail": f"start: {started.error_details.message}"}
        pdf = Path(os.environ["MORGANA_READ_CHECK_PDF"])
        parsed = await parser.parse(pdf.read_bytes(), pdf.name)
        if not parsed.is_success:
            return {"ok": False, "detail": f"read: {parsed.error_details.message}"}
        text = parsed.value.markdown()
        missing = [line for line in self.EXPECTED if line not in text]
        if parsed.value.status != "ok" or missing:
            return {"ok": False, "detail": f"status {parsed.value.status}, missing {missing}"}
        return {"ok": True}


print(json.dumps(asyncio.run(ReadCheck().run())))

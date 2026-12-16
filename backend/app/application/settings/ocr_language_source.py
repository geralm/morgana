from __future__ import annotations

from app.ports.instance import IInstanceStore
from app.ports.read_views import IReadViews, ISettingsReads


class OcrLanguageSource:
    """The OCR language for the document reader: the first code of `settings.ocr_languages` (DL-55)."""

    DEFAULT = "spa"

    def __init__(self, units: IReadViews[ISettingsReads], instance: IInstanceStore) -> None:
        self._units = units
        self._instance = instance

    async def current(self) -> str:
        if not self._instance.is_open():   # before setup: the default (both languages are provisioned)
            return self.DEFAULT
        async with self._units.read() as uow:
            found = await uow.settings.get()
        if not found.is_success or found.value is None:
            return self.DEFAULT
        first = found.value.ocr_languages.split(",")[0].strip()
        return first or self.DEFAULT

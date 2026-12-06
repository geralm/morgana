from __future__ import annotations


class LanguageCatalog:
    """Languages the owner can choose for server-written text such as cards (DL-48)."""

    SUPPORTED = ("en", "es")
    DEFAULT = "en"

    def is_known(self, code: str) -> bool:
        return code in self.SUPPORTED

    def from_browser(self, tag: str | None) -> str:
        """"es-ES" → "es"; anything unsupported → English."""
        base = (tag or "").split("-")[0].strip().lower()
        return base if self.is_known(base) else self.DEFAULT

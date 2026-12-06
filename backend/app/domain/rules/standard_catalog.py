from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from app.domain.models.enums import CategoryKind


@dataclass(frozen=True)
class StandardEntry:
    """One standard category, subcategory or tag, named in one language."""

    name: str
    kind: CategoryKind
    children: tuple[str, ...] = ()


class StandardCatalog:
    """The standard catalog in `catalog_seed.json` (FR-CLS-1, DL-74), in English or Spanish."""

    SOURCE = Path(__file__).resolve().parent.parent / "catalog_seed.json"
    LANGUAGES = ("en", "es")

    def __init__(self, source: Path = SOURCE) -> None:
        self._data = json.loads(source.read_text(encoding="utf-8"))

    def entries(self, language: str) -> list[StandardEntry]:
        lang = language if language in self.LANGUAGES else "en"
        categories = [StandardEntry(c["name"][lang], CategoryKind.CATEGORY,
                                    tuple(child["name"][lang] for child in c.get("children", [])))
                      for c in self._data["categories"]]
        tags = [StandardEntry(t["name"][lang], CategoryKind.TAG) for t in self._data["tags"]]
        return categories + tags

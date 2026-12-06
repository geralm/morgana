from __future__ import annotations

from app.domain.models.category import Category
from app.domain.models.enums import CategoryKind


class TagPalette:
    """DL-150: each tag's color slot (0-7), in a fixed order: tags by creation time, then name, take the next slot in
    turn. A new tag never repaints the existing ones; a 9th tag reuses slot 0 (its name is always shown beside the
    color, so identity never rests on color alone)."""

    SLOTS = 8

    def slots(self, categories: list[Category]) -> dict[str, int]:
        tags = sorted((c for c in categories if c.kind is CategoryKind.TAG), key=lambda c: (c.created_at, c.name.casefold()))
        return {tag.id: index % self.SLOTS for index, tag in enumerate(tags)}

from __future__ import annotations

from typing import Any


class ClassifyOption:
    """The `classify` command a classification card option runs (DL-76): the owner's choice, so the record
    becomes user-confirmed and the hint learns it (FR-CLS-4, FR-CLS-8)."""

    PREFIX = "category:"

    @staticmethod
    def command(subject: dict[str, Any], category_id: str) -> dict[str, Any]:
        return {"command": "classify", "classifications": [{
            "record_type": subject.get("record_type"), "record_id": subject.get("record_id"),
            "category_id": category_id, "tag_ids": None, "source": "user_confirmed"}]}

    @classmethod
    def chosen(cls, option_id: str) -> str | None:
        """`category:<id>` → the id, for a category other than the suggestion."""
        return option_id[len(cls.PREFIX):] or None if option_id.startswith(cls.PREFIX) else None

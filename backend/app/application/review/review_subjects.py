from __future__ import annotations

from typing import Any


class ReviewSubjects:
    """The existing records a review item is about (DL-52): a change to any of them outdates the card.

    For a proposal, the records its stored command would change; for a follow-up, its movement.
    New records a command would create are not subjects: approval validates them again (DL-9).
    """

    _SINGLE = ("record_id", "movement_id", "from_movement_id", "to_movement_id", "link_id", "review_item_id",
               "category_id", "hint_id", "equivalence_group_id")
    _LISTS = ("movement_ids",)

    def of_command(self, command_json: dict[str, Any]) -> list[str]:
        ids: list[str] = []
        for sub in command_json.get("commands", []):           # bulk
            ids.extend(self.of_command(sub))
        for key in self._SINGLE:
            value = command_json.get(key)
            if isinstance(value, str):
                ids.append(value)
        for key in self._LISTS:
            ids.extend(v for v in command_json.get(key) or [] if isinstance(v, str))
        for entry in command_json.get("classifications") or []:   # classify (Epic 6)
            if isinstance(entry.get("record_id"), str):
                ids.append(entry["record_id"])
        for movement in command_json.get("movements") or []:   # the expense a new refund is for (FR-MOV-2)
            ids.extend(v for v in movement.get("links_to") or [] if isinstance(v, str))
        return list(dict.fromkeys(ids))

    def of_follow_up(self, subject: dict[str, Any]) -> list[str]:
        """Its movement and, for a classification card, the product it is about."""
        ids = [subject.get("movement_id"), subject.get("record_id")]
        return list(dict.fromkeys(i for i in ids if isinstance(i, str)))

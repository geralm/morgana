from __future__ import annotations

import dataclasses
import json
from typing import Any

from fastapi.encoders import jsonable_encoder

from app.application.operations.context import OperationResult, OperationStatus
from app.shared.result import ErrorDetail, Result


class ToolResult:
    """Compact JSON for the model: what happened, ids, and nothing it could misread as a total (rule 2)."""

    NOTES = {
        OperationStatus.COMMITTED: "Saved.",
        OperationStatus.PROPOSED: "Not saved yet: waiting for the owner's approval.",
        OperationStatus.NO_CHANGE: "Nothing changed.",
        OperationStatus.PREVIEW: "Preview only; nothing was saved.",
    }

    def operation(self, result: Result[OperationResult, ErrorDetail]) -> str:
        if not result.is_success:
            return self.failure(result.error_details)
        value = result.value
        out: dict[str, Any] = {"status": value.status.value, "note": self.NOTES[value.status],
                               "created_ids": list(value.created_ids), "review_item_ids": list(value.review_item_ids),
                               "group_id": value.group_id}
        if "matching" in value.details:   # FR-DUP-2–4: what matching did, so the reply can say it
            out["matching"] = value.details["matching"]
        if value.summary.links_removed or value.summary.records_affected > 1:
            # FR-EDT-6 (DL-20): the figures of a bulk change come from the operation, never from the model
            out["summary"] = {k: v for k, v in dataclasses.asdict(value.summary).items() if k != "removed_link_ids"}
        if value.details.get("decisions"):   # FR-MOD-5: Automatic settled these itself; the report lists them
            out["decided_by_agent"] = len(value.details["decisions"])
        if "attached" in value.details:
            out["attached"] = [{k: v for k, v in a.items() if k != "items_added"} for a in value.details["attached"]]
        return self.dump(out)

    def failure(self, error: ErrorDetail | None) -> str:
        detail = error or ErrorDetail("unexpected", "Unexpected error.")
        return self.dump({"status": "failed", "code": detail.code, "message": detail.message,
                          "details": detail.details})

    @staticmethod
    def dump(value: Any) -> str:
        return json.dumps(jsonable_encoder(value), ensure_ascii=False)

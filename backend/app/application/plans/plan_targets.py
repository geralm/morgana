from __future__ import annotations

from typing import Any

from app.application.review.review_subjects import ReviewSubjects
from app.domain.models.filter import Filter, FilterOp
from app.ports.persistence import IUnitOfWork
from app.shared.result import ErrorDetail, Result


class PlanTargets:
    """The existing records a plan step would change, with the version each had (FR-MOD-3). Read from the audit log,
    which holds every record's snapshots whatever its table: a step is out of date when one of them has a newer
    version (changed or deleted) when the plan runs. Records the step would create are not targets."""

    def __init__(self, subjects: ReviewSubjects) -> None:
        self._subjects = subjects

    async def versions(self, uow: IUnitOfWork, command_json: dict[str, Any]) -> Result[dict[str, int | None], ErrorDetail]:
        ids = self._subjects.of_command(command_json)
        if not ids:
            return Result.ok({})
        found = await uow.audit.find(Filter.all().and_("record_id", FilterOp.IN, ids))
        if not found.is_success:
            return found.propagate()
        latest: dict[str, int | None] = {i: None for i in ids}
        for entry in found.value:
            version = (entry.after_json or {}).get("version")
            if entry.after_json is None or entry.after_json.get("purged"):
                version = -1   # purged or removed: never equal to what the plan saw
            current = latest[entry.record_id]
            if current is None or (isinstance(version, int) and version > current) or version == -1:
                latest[entry.record_id] = version
        return Result.ok(latest)

    @staticmethod
    def changed(planned: dict[str, int | None], now: dict[str, int | None]) -> list[str]:
        return [record_id for record_id, version in planned.items() if now.get(record_id) != version]

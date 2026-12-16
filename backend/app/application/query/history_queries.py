from __future__ import annotations

from typing import Any

from app.domain.models.audit import AuditEntry
from app.domain.models.filter import Filter, FilterOp
from app.ports.read_views import IHistoryReads, IReadViews
from app.shared.result import ErrorDetail, ErrorType, Result


class HistoryQueries:
    """`GET /api/history` (api.md, FR-EDT-3): the audit of one record, of a movement with its products, links,
    evidence and tags, or of one operation group; newest first, each entry with its group (the unit of undo) and
    whether that group was undone."""

    _BESIDE = ("item", "link", "evidence", "movement_tag", "receipt_discount")

    def __init__(self, units: IReadViews[IHistoryReads]) -> None:
        self._units = units

    async def of_record(self, record_id: str) -> Result[list[dict[str, Any]], ErrorDetail]:
        async with self._units.read() as uow:
            own = await uow.audit.find(Filter.where(record_id=record_id))
            if not own.is_success:
                return own.propagate()
            related: list[AuditEntry] = []
            if any(e.record_type == "movement" for e in own.value):   # its products, links, evidence…
                beside = await uow.audit.find(Filter.all().and_("record_type", FilterOp.IN, list(self._BESIDE)))
                if not beside.is_success:
                    return beside.propagate()
                related = [e for e in beside.value if record_id in self._mentions(e)]
                items = {e.record_id for e in related if e.record_type == "item"}
                if items:
                    tags = await uow.audit.find(Filter.where(record_type="item_tag"))
                    if not tags.is_success:
                        return tags.propagate()
                    related += [e for e in tags.value if items & set(self._mentions(e))]
            return await self._render(uow, own.value + related)

    async def of_group(self, group_id: str) -> Result[list[dict[str, Any]], ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.audit.find(Filter.where(operation_group_id=group_id))
            if not found.is_success:
                return found.propagate()
            if not found.value:
                return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "No such change.", {"id": group_id}))
            return await self._render(uow, found.value)

    @staticmethod
    def _mentions(entry: AuditEntry) -> list[str]:
        row = entry.after_json or entry.before_json or {}
        return [str(row.get(k)) for k in ("movement_id", "from_movement_id", "to_movement_id", "item_id") if row.get(k)]

    async def _render(self, uow: Any, entries: list[AuditEntry]) -> Result[list[dict[str, Any]], ErrorDetail]:
        groups = await uow.operation_groups.find(Filter.all().and_(
            "id", FilterOp.IN, list({e.operation_group_id for e in entries}))) if entries else None
        if groups is not None and not groups.is_success:
            return groups
        by_id = {g.id: g for g in (groups.value if groups else [])}
        seen: set[str] = set()
        out = []
        # Times are to the second: within one second a record's later version comes first.
        for e in sorted(entries, key=lambda e: (e.at, int((e.after_json or e.before_json or {}).get("version") or 0)),
                        reverse=True):
            if e.id in seen:
                continue
            seen.add(e.id)
            before, after = e.before_json or {}, e.after_json or {}
            changed = sorted(k for k in set(before) | set(after)
                             if before.get(k) != after.get(k) and k not in ("version", "updated_at", "created_at"))
            group = by_id.get(e.operation_group_id)
            out.append({"id": e.id, "at": e.at, "action": e.action.value, "record_type": e.record_type,
                        "record_id": e.record_id, "actor": e.actor.value, "mode": e.mode.value,
                        "trigger_type": e.trigger_type.value, "group_id": e.operation_group_id,
                        "group_label": group.label if group else None,
                        "undone": bool(group and group.undone_by), "version": after.get("version"),
                        "changes": {k: {"before": before.get(k), "after": after.get(k)} for k in changed}
                        if e.action.value == "update" else {}})
        return Result.ok(out)

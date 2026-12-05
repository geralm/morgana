from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.application.review.review_queries import ReviewQueries
from app.domain.models.audit import AuditEntry, OperationGroup
from app.domain.models.enums import Actor, AuditAction, Mode, ReviewStatus
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result


class CompletionReport:
    """FR-MOD-5, DL-104: what the agent did in Automatic Mode for one message, read back from the audit log (never
    from what the model said, rule 2): registered, attached, linked, classified by hint and by agent judgment, values
    left pending, foreign amounts waiting for the home-currency amount, deletions with their FR-EDT-6 summary, other
    changes, cards still open, and each agent decision with its group so it can be reviewed or undone."""

    _PENDING_FIELDS = ("type_status", "date_status", "amount_status", "merchant_status", "line_total_status",
                       "quantity_status", "unit_price_status")
    _CATEGORY_SOURCES = {"hint": "by_hint", "agent_judgment": "by_agent"}

    def __init__(self, units: IUnitOfWorkFactory, cards: ReviewQueries) -> None:
        self._units = units
        self._cards = cards

    async def build(self, message_id: str) -> Result[dict[str, Any] | None, ErrorDetail]:
        async with self._units.read() as uow:
            entries = await uow.audit.find(Filter.where(trigger_id=message_id))
            if not entries.is_success:
                return entries
            ids = sorted({e.operation_group_id for e in entries.value})
            groups = await uow.operation_groups.find(Filter.all()) if ids else Result.ok([])
            settings = await uow.settings.get()
        if not groups.is_success:
            return groups
        agent_groups = {g.id: g for g in groups.value
                        if g.id in ids and g.actor is Actor.AGENT and g.mode is Mode.AUTOMATIC}
        if not agent_groups:
            return Result.ok(None)   # nothing the agent did on its own: no report (Pilot keeps its summary)
        by_group: dict[str, list[AuditEntry]] = defaultdict(list)
        for entry in entries.value:
            by_group[entry.operation_group_id].append(entry)
        report: dict[str, Any] = {
            "type": "report", "currency": settings.value.home_currency if settings.is_success and settings.value else None,
            "registered": [], "attached": 0, "linked": 0, "classified": {"by_hint": 0, "by_agent": 0},
            "pending_values": 0, "foreign_pending": 0, "deleted": [], "changed": 0, "cards_open": 0, "decisions": []}
        decided: list[tuple[str, str]] = []   # (review item, group)
        for group_id, group in agent_groups.items():
            self._read_group(group, by_group[group_id], report, decided)
        report["cards_open"] = await self._open_cards(entries.value)
        report["decisions"] = await self._decisions(decided)
        return Result.ok(report)

    def _read_group(self, group: OperationGroup, entries: list[AuditEntry], report: dict[str, Any],
                    decided: list[tuple[str, str]]) -> None:
        decision = any(e.record_type == "review_item" and ((e.after_json or {}).get("resolution_json") or {})
                       .get("decided_by") == "agent" for e in entries)
        deleted = [e for e in entries if e.record_type == "movement" and e.action is AuditAction.SOFT_DELETE]
        if deleted:
            summary = group.summary_json or {}
            report["deleted"].append({"group_id": group.id, "records": summary.get("records_affected", len(deleted)),
                                      "total_amount_minor": summary.get("total_amount_minor", 0),
                                      "pending_amounts": summary.get("pending_amounts", 0),
                                      "user_reviewed": summary.get("user_reviewed", 0),
                                      "links_removed": summary.get("links_removed", 0)})
        for e in entries:
            after, before = e.after_json or {}, e.before_json or {}
            if e.record_type == "review_item" and (after.get("resolution_json") or {}).get("decided_by") == "agent":
                decided.append((e.record_id, group.id))
            elif e.record_type in ("movement", "item") and e.action is AuditAction.CREATE:
                report["pending_values"] += sum(1 for f in self._PENDING_FIELDS if after.get(f) == "pending")
                if e.record_type == "movement":
                    report["registered"].append({k: after.get(k) for k in ("id", "type", "date", "amount_minor",
                                                                             "merchant", "note")})
                    if after.get("currency_choice") == "convert" and after.get("amount_status") == "pending":
                        report["foreign_pending"] += 1   # FR-EXT-7: converted; the home amount is still to come
            elif e.record_type == "link" and e.action in (AuditAction.CREATE, AuditAction.LINK):
                report["linked"] += 1
            elif e.record_type in ("movement", "item") and e.action is AuditAction.UPDATE:
                source = after.get("category_source")
                if after.get("category_id") != before.get("category_id") and source in self._CATEGORY_SOURCES:
                    report["classified"][self._CATEGORY_SOURCES[source]] += 1
                elif e.record_type == "movement" and decision:
                    report["attached"] += 1      # "same purchase": the existing movement took the new input
                elif e.record_type == "movement" and not deleted:
                    report["changed"] += 1

    async def _open_cards(self, entries: list[AuditEntry]) -> int:
        """Cards created for this message that still wait for the owner (unclear type, proposals, no suggestion)."""
        created = {e.record_id for e in entries if e.record_type == "review_item" and e.action is AuditAction.CREATE}
        if not created:
            return 0
        cards = await self._cards.cards(sorted(created))
        return sum(1 for c in cards.value if c["status"] == ReviewStatus.OPEN.value) if cards.is_success else 0

    async def _decisions(self, decided: list[tuple[str, str]]) -> list[dict[str, Any]]:
        """One entry per decision (a group): its cards' titles and the chosen options, for Review and Undo."""
        if not decided:
            return []
        cards = await self._cards.cards(sorted({i for i, _ in decided}))
        found = {c["id"]: c for c in cards.value} if cards.is_success else {}
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for review_item_id, group_id in decided:
            if review_item_id in found:
                grouped[group_id].append(found[review_item_id])
        return [{"group_id": group_id, "kind": items[0]["kind"],
                 "cards": [{"review_item_id": c["id"], "title": c["title"],
                            "body": c["body"] if c["kind"] != "classification" else None,
                            "chosen": (c.get("resolution") or {}).get("label")} for c in items]}
                for group_id, items in grouped.items()]

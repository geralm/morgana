from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.domain.models.enums import Lifecycle, MovementType, ValueStatus
from app.domain.models.filter import Filter, FilterOp
from app.domain.models.movement import Item, Movement
from app.ports.persistence import IUnitOfWork, IUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result


class MovementStatus(str, Enum):
    TO_CONFIRM = "to_confirm"
    CONFIRMED = "confirmed"


@dataclass(frozen=True)
class MovementFilter:
    """The dashboard's movement filters (DL-123). A category matches the movement's own category or any of its
    products', including subcategories."""

    date_from: dt.date | None = None
    date_to: dt.date | None = None
    type: MovementType | None = None
    account_id: str | None = None
    category_id: str | None = None
    text: str | None = None
    pending: bool = False
    status: MovementStatus | None = None   # DL-184: the list's selector
    include_deleted: bool = False


class MovementBrowser:
    """Movements as the dashboard lists and opens them (FR-DSH-1): a filtered page, newest first, and one movement
    with its products, tags, evidence, links and discounts. Only records, never totals (rule 2: figures come from
    the query engine)."""

    PAGE = 50
    _PENDING = ValueStatus.PENDING

    def __init__(self, units: IUnitOfWorkFactory) -> None:
        self._units = units

    async def page(self, filters: MovementFilter, offset: int = 0,
                   limit: int = PAGE) -> Result[dict[str, Any], ErrorDetail]:
        where = Filter.all()
        if not filters.include_deleted:
            where = where.and_("lifecycle", FilterOp.EQ, Lifecycle.ACTIVE)
        for name, op, value in (("date", FilterOp.GE, filters.date_from), ("date", FilterOp.LE, filters.date_to),
                                ("type", FilterOp.EQ, filters.type), ("account_id", FilterOp.EQ, filters.account_id)):
            if value is not None:
                where = where.and_(name, op, value)
        async with self._units.read() as uow:
            movements = await uow.movements.find(where, order_by=["-date", "-created_at"])
            items = await uow.items.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
            names = await self._names(uow)
        for found in (movements, items, names):
            if not found.is_success:
                return found.propagate()
        by_movement: dict[str, list[Item]] = {}
        for item in items.value:
            by_movement.setdefault(item.movement_id, []).append(item)
        wanted = self._categories(filters.category_id, names.value["parents"]) if filters.category_id else None
        text = filters.text.casefold().strip() if filters.text else ""
        rows = [m for m in movements.value if self._keeps(m, by_movement.get(m.id, []), filters, wanted, text)]
        size = max(1, min(limit, self.PAGE))
        shown = rows[max(0, offset):max(0, offset) + size]
        return Result.ok({"movements": [self._row(m, by_movement.get(m.id, []), names.value) for m in shown],
                          "next_offset": offset + size if offset + size < len(rows) else None})

    async def detail(self, movement_id: str) -> Result[dict[str, Any], ErrorDetail]:
        async with self._units.read() as uow:
            movement = await uow.movements.get(movement_id)
            if not movement.is_success:
                return movement.propagate()
            if movement.value is None:
                return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Movement not found.",
                                                                    {"id": movement_id}))
            items = await uow.items.find(Filter.where(movement_id=movement_id), order_by=["position"])
            ids = [i.id for i in items.value] if items.is_success else []
            item_tags = await uow.item_tags.find(Filter.all().and_("item_id", FilterOp.IN, ids)) if ids else None
            movement_tags = await uow.movement_tags.find(Filter.where(movement_id=movement_id))
            discounts = await uow.receipt_discounts.find(Filter.where(movement_id=movement_id,
                                                                      lifecycle=Lifecycle.ACTIVE))
            links_from = await uow.links.find(Filter.where(from_movement_id=movement_id, lifecycle=Lifecycle.ACTIVE))
            links_to = await uow.links.find(Filter.where(to_movement_id=movement_id, lifecycle=Lifecycle.ACTIVE))
            evidence = await uow.evidence.find(Filter.where(movement_id=movement_id))
            names = await self._names(uow)
            for found in (items, item_tags, movement_tags, discounts, links_from, links_to, evidence, names):
                if found is not None and not found.is_success:
                    return found
            others = [link.to_movement_id if link.from_movement_id == movement_id else link.from_movement_id
                      for link in links_from.value + links_to.value]
            linked = await uow.movements.find(Filter.all().and_("id", FilterOp.IN, others)) if others else None
            if linked is not None and not linked.is_success:
                return linked
        n = names.value
        tags: dict[str, list[str]] = {}
        for tag in item_tags.value if item_tags else []:
            tags.setdefault(tag.item_id, []).append(tag.category_id)
        other = {m.id: m for m in (linked.value if linked else [])}
        m = movement.value
        return Result.ok({
            **self._row(m, [i for i in items.value if i.lifecycle is Lifecycle.ACTIVE], n),
            "type_status": m.type_status.value, "merchant_status": m.merchant_status.value if m.merchant_status else None,
            "original_amount_text": m.original_amount_text,
            "currency_choice": m.currency_choice.value if m.currency_choice else None,
            "counter_account_id": m.counter_account_id, "counter_account": n["accounts"].get(m.counter_account_id),
            "category_status": m.category_status.value if m.category_status else None,
            "tags": [t.category_id for t in movement_tags.value],
            "items": [self._item(i, tags.get(i.id, []), n) for i in items.value],
            "discounts": [{"id": d.id, "amount_minor": d.amount_minor, "text": d.original_text} for d in discounts.value],
            "links": [{"id": link.id, "kind": link.kind.value, "decided_by": link.decided_by.value,
                       "role": "from" if link.from_movement_id == movement_id else "to",
                       "other": self._brief(other.get(link.to_movement_id if link.from_movement_id == movement_id
                                                      else link.from_movement_id))}
                      for link in links_from.value + links_to.value],
            "evidence": [{"id": e.id, "document_id": e.document_id, "item_id": e.item_id, "kind": e.kind.value,
                          "page": e.page, "field": e.field, "source_text": e.source_text} for e in evidence.value],
            "version": m.version, "created_at": m.created_at, "updated_at": m.updated_at})

    async def _names(self, uow: IUnitOfWork) -> Result[dict[str, dict[str, Any]], ErrorDetail]:
        accounts = await uow.accounts.find(Filter.all())
        categories = await uow.categories.find(Filter.all())
        for found in (accounts, categories):
            if not found.is_success:
                return found.propagate()
        return Result.ok({"accounts": {a.id: a.name for a in accounts.value},
                          "categories": {c.id: c.name for c in categories.value},
                          "parents": {c.id: c.parent_id for c in categories.value}})

    @staticmethod
    def _categories(category_id: str, parents: dict[str, str | None]) -> set[str]:
        """The category and every category under it."""
        found = {category_id}
        grew = True
        while grew:
            more = {c for c, p in parents.items() if p in found and c not in found}
            found |= more
            grew = bool(more)
        return found

    def _keeps(self, m: Movement, items: list[Item], filters: MovementFilter, wanted: set[str] | None,
               text: str) -> bool:
        if wanted is not None and m.category_id not in wanted and not any(i.category_id in wanted for i in items):
            return False
        if text and not any(text in (s or "").casefold() for s in (m.merchant, m.note, *(i.original_text for i in items))):
            return False
        pending = self._has_pending(m, items)
        if filters.status is not None and pending != (filters.status is MovementStatus.TO_CONFIRM):
            return False
        return not filters.pending or pending

    def _needed(self, m: Movement, items: list[Item]) -> list[ValueStatus | None]:
        """DL-184: the values a movement's totals need: its type, date, amount and merchant, and each product's line
        total. A product's quantity or unit price left pending shows on its line, but never keeps the movement
        "to confirm" (FR-EXT-4)."""
        return [m.type_status, m.date_status, m.amount_status, m.merchant_status, *(i.line_total_status for i in items)]

    def _has_pending(self, m: Movement, items: list[Item]) -> bool:
        return self._PENDING in self._needed(m, items)

    def _row(self, m: Movement, items: list[Item], n: dict[str, dict[str, Any]]) -> dict[str, Any]:
        return {"id": m.id, "type": m.type.value, "date": m.date, "date_status": m.date_status.value,
                "amount_minor": m.amount_minor, "amount_status": m.amount_status.value, "merchant": m.merchant,
                "note": m.note, "account_id": m.account_id, "account": n["accounts"].get(m.account_id),
                "category_id": m.category_id, "category": n["categories"].get(m.category_id),
                "category_source": m.category_source.value if m.category_source else None,
                "decided_by": m.decided_by.value if m.decided_by else None, "lifecycle": m.lifecycle.value,
                "item_count": len(items), "pending": self._has_pending(m, items), **self._completion(m, items),
                "version": m.version}

    def _completion(self, m: Movement, items: list[Item]) -> dict[str, int]:
        """DL-184: how many of the needed values are given, for the list's completion bar (counts, not figures)."""
        needed = self._needed(m, items)
        return {"resolved": sum(1 for v in needed if v is not self._PENDING), "needed": len(needed)}

    @staticmethod
    def _item(i: Item, tags: list[str], n: dict[str, dict[str, Any]]) -> dict[str, Any]:
        def status(v: ValueStatus | None) -> str | None:
            return v.value if v else None
        return {"id": i.id, "position": i.position, "text": i.original_text,
                "quantity": str(i.quantity) if i.quantity is not None else None, "quantity_status": status(i.quantity_status),
                "unit_price_minor": i.unit_price_minor, "unit_price_status": status(i.unit_price_status),
                "line_total_minor": i.line_total_minor, "line_total_status": status(i.line_total_status),
                "discount_minor": i.discount_minor,
                "package_size": f"{i.package_size_value} {i.package_size_unit.value}" if i.package_size_value is not None
                and i.package_size_unit else None,
                "category_id": i.category_id, "category": n["categories"].get(i.category_id),
                "category_source": i.category_source.value if i.category_source else None,
                "category_status": status(i.category_status), "decided_by": i.decided_by.value if i.decided_by else None,
                "tags": tags, "lifecycle": i.lifecycle.value, "version": i.version}

    @staticmethod
    def _brief(m: Movement | None) -> dict[str, Any] | None:
        if m is None:
            return None
        return {"id": m.id, "type": m.type.value, "date": m.date, "amount_minor": m.amount_minor,
                "merchant": m.merchant, "note": m.note, "lifecycle": m.lifecycle.value}

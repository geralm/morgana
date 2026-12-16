from __future__ import annotations

from typing import Any

from app.application.plans.plan_card_builder import PlanCardBuilder
from app.application.review.card_builder import CardBuilder, CardContext
from app.application.review.card_text import CardText
from app.domain.models.enums import ReviewStatus
from app.domain.models.filter import Filter, FilterOp
from app.domain.models.review import ReviewItem
from app.ports.persistence import IUnitOfWork, IUnitOfWorkFactory
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.result import ErrorDetail, ErrorType, Result


class ReviewQueries:
    """Cards for the queue, the chat and events (FR-REV-1): one place reads review items and renders them."""

    def __init__(self, units: IUnitOfWorkFactory, builder: CardBuilder, currencies: CurrencyCatalog,
                 plans: PlanCardBuilder) -> None:
        self._plans = plans
        self._units = units
        self._builder = builder
        self._currencies = currencies

    async def list(self, status: ReviewStatus | None = ReviewStatus.OPEN) -> Result[list[dict[str, Any]], ErrorDetail]:
        where = Filter.all() if status is None else Filter.where(status=status)
        async with self._units.read() as uow:
            found = await uow.review_items.find(where, order_by=["created_at"])
            if not found.is_success:
                return found.propagate()
            return await self._render(uow, found.value)

    async def cards(self, ids: list[str]) -> Result[list[dict[str, Any]], ErrorDetail]:
        """Cards by id in the given order; unknown ids are skipped (chat history, events). A chat message may also
        show a plan card (FR-MOD-2): ids that are not review items are looked up as plans."""
        if not ids:
            return Result.ok([])
        async with self._units.read() as uow:
            found = await uow.review_items.find(Filter.all().and_("id", FilterOp.IN, list(ids)))
            if not found.is_success:
                return found.propagate()
            rendered = await self._render(uow, found.value)
            if not rendered.is_success:
                return rendered.propagate()
            cards = {c["id"]: c for c in rendered.value}
            missing = [i for i in ids if i not in cards]
            if missing:
                plans = await uow.plans.find(Filter.all().and_("id", FilterOp.IN, missing))
                settings = await uow.settings.get()
                if not plans.is_success or not settings.is_success:
                    return plans if not plans.is_success else settings
                s = settings.value
                text = CardText(s.language if s else "en", s.home_currency if s else None, self._currencies)
                cards |= {p.id: self._plans.build(p, text) for p in plans.value}
        return Result.ok([cards[i] for i in dict.fromkeys(ids) if i in cards])

    async def card(self, review_item_id: str) -> Result[dict[str, Any], ErrorDetail]:
        found = await self.cards([review_item_id])
        if not found.is_success:
            return found.propagate()
        if not found.value:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Review item not found.",
                                                                {"id": review_item_id}))
        return Result.ok(found.value[0])

    async def ids_for_message(self, message_id: str) -> Result[list[str], ErrorDetail]:
        """The cards a chat message led to, oldest first: they are shown under its reply."""
        async with self._units.read() as uow:
            found = await uow.review_items.find(Filter.where(message_id=message_id), order_by=["created_at"])
        return found if not found.is_success else Result.ok([r.id for r in found.value])

    async def agent_decisions(self, ids: list[str] | None = None,
                              limit: int = 50) -> Result[list[dict[str, Any]], ErrorDetail]:
        """FR-MOD-5/6, DL-106: the cards the agent settled in Automatic, newest first, one entry per decision (its
        operation group) with each card's title and chosen option, for Review and Undo. Listed whatever the current
        mode; an undone decision's card is dismissed (DL-73), so it is no longer listed."""
        where = Filter.where(status=ReviewStatus.RESOLVED)
        if ids is not None:
            where = where.and_("id", FilterOp.IN, list(ids)) if ids else None
        if where is None:
            return Result.ok([])
        async with self._units.read() as uow:
            found = await uow.review_items.find(where, order_by=["-resolved_at"])
            if not found.is_success:
                return found.propagate()
            mine = [i for i in found.value if (i.resolution_json or {}).get("decided_by") == "agent"]
            cards = await self._render(uow, mine)
        if not cards.is_success:
            return cards.propagate()
        decisions: dict[str, dict[str, Any]] = {}
        for item, card in zip(mine, cards.value):
            group_id = (item.resolution_json or {}).get("group_id")
            entry = decisions.setdefault(group_id, {"group_id": group_id, "kind": card["kind"],
                                                    "decided_at": item.resolved_at, "cards": []})
            entry["cards"].append({"review_item_id": card["id"], "version": card["version"], "title": card["title"],
                                   "body": card["body"] if card["kind"] != "classification" else None,
                                   "chosen": (card.get("resolution") or {}).get("label"),
                                   "options": [{"id": o["id"], "label": o["label"]} for o in card["options"]]})
        return Result.ok(list(decisions.values())[:max(1, limit)])

    async def open_count(self) -> Result[int, ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.review_items.find(Filter.where(status=ReviewStatus.OPEN))
        return found if not found.is_success else Result.ok(len(found.value))

    async def _render(self, uow: IUnitOfWork, items: list[ReviewItem]) -> Result[list[dict[str, Any]], ErrorDetail]:
        ctx = await self._context(uow, items)
        if not ctx.is_success:
            return ctx.propagate()
        return Result.ok([self._builder.build(item, ctx.value) for item in items])

    async def _context(self, uow: IUnitOfWork, items: list[ReviewItem]) -> Result[CardContext, ErrorDetail]:
        settings = await uow.settings.get()
        accounts = await uow.accounts.find(Filter.all())
        categories = await uow.categories.find(Filter.all())
        for found in (settings, accounts, categories):
            if not found.is_success:
                return found.propagate()
        s = settings.value
        ctx = CardContext(text=CardText(s.language if s else "en", s.home_currency if s else None, self._currencies),
                          accounts={a.id: a for a in accounts.value}, categories={c.id: c for c in categories.value})
        targets = await self._targets(uow, items)
        if not targets.is_success:
            return targets.propagate()
        ctx.review_items = targets.value
        everything = items + list(targets.value.values())
        movement_ids = {i for item in everything for i in item.subject_json.get("record_ids", [])}
        movement_ids |= {str(item.subject_json["movement_id"]) for item in everything if "movement_id" in item.subject_json}
        message_ids = [item.message_id for item in everything if item.message_id]
        if movement_ids:
            movements = await uow.movements.find(Filter.all().and_("id", FilterOp.IN, sorted(movement_ids)))
            evidence = await uow.evidence.find(Filter.all().and_("movement_id", FilterOp.IN, sorted(movement_ids)))
            for found in (movements, evidence):
                if not found.is_success:
                    return found.propagate()
            ctx.movements = {m.id: m for m in movements.value}
            for e in evidence.value:
                ctx.evidence.setdefault(e.movement_id, []).append(e)
        record_ids = sorted({i for item in everything for i in item.subject_json.get("record_ids", [])})
        if record_ids:   # products, hints and groups named by Epic 6 proposals
            products = await uow.items.find(Filter.all().and_("id", FilterOp.IN, record_ids))
            hints = await uow.hints.find(Filter.all().and_("id", FilterOp.IN, record_ids))
            groups = await uow.equivalences.find(Filter.all().and_("id", FilterOp.IN, record_ids))
            for found in (products, hints, groups):
                if not found.is_success:
                    return found.propagate()
            ctx.items = {i.id: i for i in products.value}
            ctx.hints = {h.id: h for h in hints.value}
            ctx.equivalences = {g.id: g for g in groups.value}
        if message_ids:
            documents = await uow.documents.find(Filter.all().and_("message_id", FilterOp.IN, sorted(set(message_ids))))
            if not documents.is_success:
                return documents.propagate()
            ctx.documents = {d.message_id: d for d in documents.value if d.message_id}
        return Result.ok(ctx)

    async def _targets(self, uow: IUnitOfWork, items: list[ReviewItem]) -> Result[dict[str, ReviewItem], ErrorDetail]:
        """The cards a confirmation card answers (resolve_review commands, DL-51)."""
        ids = sorted({str((i.proposed_operation_json or {}).get("review_item_id")) for i in items
                      if (i.proposed_operation_json or {}).get("command") == "resolve_review"})
        if not ids:
            return Result.ok({})
        found = await uow.review_items.find(Filter.all().and_("id", FilterOp.IN, ids))
        return found if not found.is_success else Result.ok({r.id: r for r in found.value})

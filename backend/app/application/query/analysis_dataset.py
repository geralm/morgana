from __future__ import annotations

from dataclasses import dataclass, field

from app.application.query.analysis_filters import AnalysisFilters
from app.domain.models.account import Account
from app.domain.models.category import Category
from app.domain.models.classification import EquivalenceGroup, EquivalenceMember
from app.domain.models.enums import HintKeyType, Lifecycle, MovementType
from app.domain.models.filter import Filter
from app.domain.models.movement import Item, Movement, ReceiptDiscount
from app.domain.rules.spending_rule import SpendingRule
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer


@dataclass
class Dataset:
    """One consistent read of everything a query needs, already filtered (INV-2: active records only)."""

    data_version: int
    movements: list[Movement]                                # active, in the filter
    items: dict[str, list[Item]] = field(default_factory=dict)           # active, by movement id, in order
    linked_back: dict[str, int] = field(default_factory=dict)            # counted refunds/reimbursements by expense
    receipt_discounts: dict[str, int] = field(default_factory=dict)      # by movement id
    item_tags: dict[str, set[str]] = field(default_factory=dict)
    movement_tags: dict[str, set[str]] = field(default_factory=dict)
    categories: dict[str, Category] = field(default_factory=dict)
    accounts: dict[str, Account] = field(default_factory=dict)
    groups: dict[str, EquivalenceGroup] = field(default_factory=dict)    # active equivalence groups
    group_of_text: dict[str, str] = field(default_factory=dict)          # norm(text) → active group id
    item_hints: dict[str, str] = field(default_factory=dict)             # norm(text) → category of its active hint

    def category_path(self, category_id: str | None) -> str | None:
        category = self.categories.get(category_id or "")
        if category is None:
            return None
        parent = self.categories.get(category.parent_id or "")
        return f"{parent.name} › {category.name}" if parent else category.name

    def top_category(self, category_id: str | None) -> str | None:
        category = self.categories.get(category_id or "")
        if category is None:
            return None
        parent = self.categories.get(category.parent_id or "")
        return (parent or category).name


class AnalysisDataset:
    """Loads and filters the records of one query in a single read, with its data version (NFR-4, FR-ANA-9).

    Movement-level filters (period, types, account, merchant, text, decided_by) are applied here; item-level
    ones (categories, tags, item text) are left to the engine through `item_matches`.
    """

    def __init__(self, units: IUnitOfWorkFactory, normalizer: TextNormalizer) -> None:
        self._units = units
        self._norm = normalizer
        self._rule = SpendingRule()

    async def load(self, date_from, date_to, filters: AnalysisFilters,  # type: ignore[no-untyped-def]
                   types: tuple[MovementType, ...]) -> Result[Dataset, ErrorDetail]:
        active = Filter.where(lifecycle=Lifecycle.ACTIVE)
        async with self._units.read() as uow:
            reads = {
                "meta": await uow.meta.get(),
                "movements": await uow.movements.find(active),
                "items": await uow.items.find(active),
                "links": await uow.links.find(active),
                "discounts": await uow.receipt_discounts.find(active),
                "item_tags": await uow.item_tags.find(Filter.all()),
                "movement_tags": await uow.movement_tags.find(Filter.all()),
                "categories": await uow.categories.find(Filter.all()),
                "accounts": await uow.accounts.find(Filter.all()),
                "groups": await uow.equivalences.find(active),
                "members": await uow.equivalence_members.find(Filter.all()),
                "hints": await uow.hints.find(Filter.where(lifecycle=Lifecycle.ACTIVE, key_type=HintKeyType.ITEM_TEXT)),
            }
        for found in reads.values():
            if not found.is_success:
                return found
        v = {k: r.value for k, r in reads.items()}
        accounts = {a.id: a for a in v["accounts"]}
        account_id: str | None = None
        if filters.account:
            wanted = self._norm.normalize(filters.account)
            account = next((a for a in accounts.values()
                            if a.id == filters.account or self._norm.normalize(a.name) == wanted), None)
            if account is None:
                return Result.fail(ErrorType.NOT_FOUND, ErrorDetail(
                    "account_missing", "No account with that name.", {"account": filters.account}))
            account_id = account.id
        items: dict[str, list[Item]] = {}
        for item in sorted(v["items"], key=lambda i: i.position):
            items.setdefault(item.movement_id, []).append(item)
        everything: list[Movement] = v["movements"]
        counted_amounts = {m.id: m.amount_minor for m in everything
                           if m.amount_minor is not None and self._rule.counted(m.amount_status)}
        linked_back: dict[str, int] = {}
        for link in v["links"]:   # FR-MOV-4: refunds and reimbursements linked to each expense
            if link.from_movement_id in counted_amounts:
                linked_back[link.to_movement_id] = linked_back.get(link.to_movement_id, 0) + counted_amounts[link.from_movement_id]
        discounts: dict[str, int] = {}
        for d in v["discounts"]:
            discounts[d.movement_id] = discounts.get(d.movement_id, 0) + d.amount_minor
        groups = {g.id: g for g in v["groups"]}
        dataset = Dataset(
            data_version=v["meta"].data_version if v["meta"] else 0,
            movements=[m for m in everything if self._keeps(m, items.get(m.id, []), date_from, date_to, filters,
                                                            types, account_id)],
            items=items, linked_back=linked_back, receipt_discounts=discounts,
            categories={c.id: c for c in v["categories"]}, accounts=accounts, groups=groups,
            group_of_text={m.item_text_norm: m.group_id for m in v["members"] if m.group_id in groups},
            item_hints={h.key_norm: h.category_id for h in v["hints"]})
        for tag in v["item_tags"]:
            dataset.item_tags.setdefault(tag.item_id, set()).add(tag.category_id)
        for tag in v["movement_tags"]:
            dataset.movement_tags.setdefault(tag.movement_id, set()).add(tag.category_id)
        return Result.ok(dataset)

    def expand(self, dataset: Dataset, category_ids: tuple[str, ...]) -> set[str]:
        """A parent category stands for itself and its subcategories."""
        wanted = set(category_ids)
        return wanted | {c.id for c in dataset.categories.values() if c.parent_id in wanted}

    def item_matches(self, dataset: Dataset, movement: Movement, item: Item | None, filters: AnalysisFilters,
                     categories: set[str]) -> bool:
        """Whether a product line (or a movement without products, `item=None`) is in the item-level filter."""
        category = item.category_id if item else movement.category_id
        if filters.category_ids and category not in categories:
            return False
        if filters.tag_ids:
            tags = dataset.movement_tags.get(movement.id, set()) | (dataset.item_tags.get(item.id, set()) if item else set())
            if not tags & set(filters.tag_ids):
                return False
        if filters.item_text:
            if item is None or self._norm.normalize(filters.item_text) not in self._norm.normalize(item.original_text):
                return False
        return True

    def _keeps(self, m: Movement, items: list[Item], date_from, date_to,  # type: ignore[no-untyped-def]
               filters: AnalysisFilters, types: tuple[MovementType, ...], account_id: str | None) -> bool:
        if types and m.type not in types:
            return False
        # An undated movement stays: the engine counts it as pending, since it could fall in the period (FR-ANA-5).
        if m.date is not None and ((date_from and m.date < date_from) or (date_to and m.date > date_to)):
            return False
        if account_id and m.account_id != account_id:
            return False
        if filters.merchant and self._norm.normalize(filters.merchant) not in self._norm.normalize(m.merchant or ""):
            return False
        if filters.text:
            wanted = self._norm.normalize(filters.text)
            if not (wanted in self._norm.normalize(m.merchant or "") or wanted in self._norm.normalize(m.note or "")
                    or any(wanted in self._norm.normalize(i.original_text) for i in items)):
                return False
        if filters.decided_by and m.decided_by is not filters.decided_by \
                and not any(i.decided_by is filters.decided_by for i in items):
            return False
        return True

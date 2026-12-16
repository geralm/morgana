from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.models.enums import CategoryKind, Lifecycle
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result


@dataclass(frozen=True)
class CatalogOption:
    id: str
    name: str   # "Food › Groceries" for a subcategory


@dataclass(frozen=True)
class EquivalenceEntry:
    id: str
    name: str
    texts: list[str]


@dataclass(frozen=True)
class AgentCatalog:
    categories: list[CatalogOption] = field(default_factory=list)
    tags: list[CatalogOption] = field(default_factory=list)
    equivalence_groups: list[EquivalenceEntry] = field(default_factory=list)


class CatalogView:
    """What the assistant may assign or refer to (DL-75, INV-7): active categories and tags with their ids,
    and the active equivalence groups (FR-CLS-9). Reads only."""

    def __init__(self, units: IUnitOfWorkFactory) -> None:
        self._units = units

    async def for_agent(self) -> Result[AgentCatalog, ErrorDetail]:
        async with self._units.read() as uow:
            categories = await uow.categories.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
            groups = await uow.equivalences.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
            members = await uow.equivalence_members.find(Filter.all())
        for found in (categories, groups, members):
            if not found.is_success:
                return found.propagate()
        by_id = {c.id: c for c in categories.value}

        def path(category_id: str) -> str:
            category = by_id[category_id]
            parent = by_id.get(category.parent_id) if category.parent_id else None
            return f"{parent.name} › {category.name}" if parent else category.name

        usable = [c for c in categories.value if c.parent_id is None or c.parent_id in by_id]
        options = sorted((CatalogOption(c.id, path(c.id)) for c in usable if c.kind is CategoryKind.CATEGORY),
                         key=lambda o: o.name.casefold())
        tags = sorted((CatalogOption(c.id, c.name) for c in usable if c.kind is CategoryKind.TAG),
                      key=lambda o: o.name.casefold())
        texts: dict[str, list[str]] = {}
        for member in members.value:
            texts.setdefault(member.group_id, []).append(member.item_text_norm)
        entries = sorted((EquivalenceEntry(g.id, g.name, sorted(texts.get(g.id, []))) for g in groups.value),
                         key=lambda e: e.name.casefold())
        return Result.ok(AgentCatalog(options, tags, entries))

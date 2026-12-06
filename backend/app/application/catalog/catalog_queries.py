from __future__ import annotations

from typing import Any

from app.domain.models.enums import Lifecycle
from app.domain.models.filter import Filter
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result


class CatalogQueries:
    """Accounts and equivalence groups as the settings sections list them (FR-SET-2, FR-CLS-9). Identifiers are
    stored masked (INV-10), so they are shown as stored."""

    def __init__(self, units: IUnitOfWorkFactory) -> None:
        self._units = units

    async def accounts(self) -> Result[list[dict[str, Any]], ErrorDetail]:
        async with self._units.read() as uow:
            found = await uow.accounts.find(Filter.all(), order_by=["name"])
            settings = await uow.settings.get()
        if not found.is_success or not settings.is_success:
            return found if not found.is_success else settings
        default = settings.value.default_account_id if settings.value else None
        return Result.ok([{"id": a.id, "name": a.name, "kind": a.kind.value, "identifier": a.identifier,
                           "created_by": a.created_by.value, "active": a.lifecycle is Lifecycle.ACTIVE,
                           "default": a.id == default, "version": a.version} for a in found.value])

    async def equivalences(self) -> Result[list[dict[str, Any]], ErrorDetail]:
        async with self._units.read() as uow:
            groups = await uow.equivalences.find(Filter.where(lifecycle=Lifecycle.ACTIVE), order_by=["name"])
            members = await uow.equivalence_members.find(Filter.all())
        if not groups.is_success or not members.is_success:
            return groups if not groups.is_success else members
        texts: dict[str, list[str]] = {}
        for m in members.value:
            texts.setdefault(m.group_id, []).append(m.item_text_norm)
        return Result.ok([{"id": g.id, "name": g.name, "item_texts": sorted(texts.get(g.id, [])), "version": g.version}
                          for g in groups.value])

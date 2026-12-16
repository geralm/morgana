from __future__ import annotations

from app.domain.models.classification import Hint
from app.domain.models.enums import CategoryKind, HintKeyType, Lifecycle
from app.domain.models.filter import Filter, FilterOp
from app.domain.rules.hint_key import HintKey
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.result import ErrorDetail, Result


class HintBook:
    """Read-only hint lookup (operations.md §5, INV-6): the active hint of each key whose category is still
    active (DL-79). Never writes; hints are changed only by the operations layer."""

    def __init__(self, units: IUnitOfWorkFactory) -> None:
        self._units = units

    async def lookup(self, keys: list[HintKey]) -> Result[dict[HintKey, Hint], ErrorDetail]:
        wanted = set(keys)
        if not wanted:
            return Result.ok({})
        async with self._units.read() as uow:
            found = await uow.hints.find(Filter.where(lifecycle=Lifecycle.ACTIVE)
                                         .and_("key_norm", FilterOp.IN, sorted({k.key_norm for k in wanted})))
            categories = await uow.categories.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not found.is_success:
            return found.propagate()
        if not categories.is_success:
            return categories.propagate()
        usable = {c.id for c in categories.value if c.kind is CategoryKind.CATEGORY}
        hints = {HintKey(h.key_type, h.key_norm): h for h in found.value if h.category_id in usable}
        return Result.ok({k: hints[k] for k in wanted if k in hints})

    async def item_hints(self) -> Result[list[Hint], ErrorDetail]:
        """Every active product-text hint with an active category: the confirmed products similar items are
        looked for among (DL-78)."""
        async with self._units.read() as uow:
            found = await uow.hints.find(Filter.where(lifecycle=Lifecycle.ACTIVE, key_type=HintKeyType.ITEM_TEXT))
            categories = await uow.categories.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not found.is_success:
            return found.propagate()
        if not categories.is_success:
            return categories.propagate()
        usable = {c.id for c in categories.value if c.kind is CategoryKind.CATEGORY}
        return Result.ok([h for h in found.value if h.category_id in usable])

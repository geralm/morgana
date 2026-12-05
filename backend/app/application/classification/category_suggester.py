from __future__ import annotations

import dataclasses
import logging

from pydantic import BaseModel, Field

from app.application.classification.hint_book import HintBook
from app.application.classification.similar_items import SimilarItems
from app.application.operations.commands.movements import NewItem, NewMovement
from app.domain.models.enums import CategoryKind, Lifecycle, MovementType
from app.domain.models.filter import Filter
from app.domain.rules.hint_key import HintKey
from app.ports.llm import ContentPart, IAgentLLMResolver
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.text_normalizer import TextNormalizer

_logger = logging.getLogger(__name__)


class SuggestedCategory(BaseModel):
    subject: str = Field(description="The subject code, e.g. s3.")
    category: str | None = Field(default=None, description="A catalog code, e.g. c7, or null.")


class SuggestedCategories(BaseModel):
    suggestions: list[SuggestedCategory] = Field(default_factory=list)


@dataclasses.dataclass(frozen=True)
class _Subject:
    movement: int
    item: int | None      # index in `items`; None: the movement itself (no products)
    text: str
    merchant: str | None


class CategorySuggester:
    """The agent's suggestion for every product (or movement without products) of an expense that has no
    hint (DL-75): one structured call that answers with codes of active catalog entries, mapped back to ids,
    so it can never assign or invent a category (FR-CLS-2, INV-7). Hinted subjects are left to the hint,
    looked up again when the registration is written. A provider failure leaves the movements as they were:
    the cards then ask without a pre-selection."""

    def __init__(self, units: IUnitOfWorkFactory, hints: HintBook, similar: SimilarItems,
                 agent_llm: IAgentLLMResolver, normalizer: TextNormalizer, instructions: str) -> None:
        self._units = units
        self._hints = hints
        self._similar = similar
        self._agent_llm = agent_llm
        self._normalizer = normalizer
        self._instructions = instructions

    async def suggest(self, movements: list[NewMovement]) -> list[NewMovement]:
        subjects = await self._unhinted(self._subjects(movements))
        if not subjects:
            return movements
        catalog = await self._catalog()
        if not catalog:
            return movements
        agent = await self._agent_llm.resolve()
        if not agent.is_success:
            return movements
        codes = {f"c{n}": category_id for n, (category_id, _) in enumerate(catalog, start=1)}
        labels = dict(catalog)
        context = await self._context(subjects, labels)
        lines = ["Catalog:"] + [f"c{n}: {label}" for n, (_, label) in enumerate(catalog, start=1)]
        lines += ["", "Subjects:"] + [f"s{n}: {s.text}" + (f" (shop: {s.merchant})" if s.merchant else "")
                                       + "".join(f" | {extra}" for extra in context.get(n - 1, []))
                                       for n, s in enumerate(subjects, start=1)]
        answer = await agent.value.structured(self._instructions, [ContentPart(text="\n".join(lines))],
                                              SuggestedCategories)
        if not answer.is_success:
            _logger.warning("classification_suggest_failed", extra={"fields": {"code": answer.error_details.code}})
            return movements
        chosen: dict[tuple[int, int | None], str] = {}
        for s in answer.value.suggestions:   # type: ignore[attr-defined]
            index = s.subject.strip().lstrip("s")
            if index.isdigit() and 1 <= int(index) <= len(subjects) and s.category in codes:
                subject = subjects[int(index) - 1]
                chosen[(subject.movement, subject.item)] = codes[s.category]
        _logger.info("classification_suggested", extra={"fields": {"subjects": len(subjects), "chosen": len(chosen)}})
        return [self._apply(m, n, chosen) for n, m in enumerate(movements)]

    async def _context(self, subjects: list[_Subject], labels: dict[str, str]) -> dict[int, list[str]]:
        """What the agent weighs (operations.md §5): the shop's merchant hint and similar confirmed products."""
        context: dict[int, list[str]] = {}
        shops = {n: HintKey.of_merchant(s.merchant, self._normalizer) for n, s in enumerate(subjects)}
        found = await self._hints.lookup([k for k in shops.values() if k is not None])
        merchant_hints = found.value if found.is_success else {}
        for n, key in shops.items():
            hint = merchant_hints.get(key) if key is not None else None
            if hint is not None and hint.category_id in labels:
                context.setdefault(n, []).append(f"shop usually: {labels[hint.category_id]}")
        similar = await self._similar.find([s.text for s in subjects])
        for n, hints in similar.items():
            shown = [f"“{h.key_norm}” → {labels[h.category_id]}" for h in hints if h.category_id in labels]
            if shown:
                context.setdefault(n, []).append("similar products you confirmed: " + "; ".join(shown))
        return context

    @staticmethod
    def _subjects(movements: list[NewMovement]) -> list[_Subject]:
        found: list[_Subject] = []
        for n, m in enumerate(movements):
            if m.type is not MovementType.EXPENSE:
                continue
            if m.items:
                found += [_Subject(n, i, item.original_text, m.merchant) for i, item in enumerate(m.items)
                          if item.category_id is None and item.original_text.strip()]
            elif m.category_id is None and (m.merchant or m.note):
                found.append(_Subject(n, None, m.note or m.merchant or "", m.merchant))
        return found

    async def _unhinted(self, subjects: list[_Subject]) -> list[_Subject]:
        keys = {id(s): (HintKey.of_item(s.text, self._normalizer) if s.item is not None
                        else HintKey.of_merchant(s.merchant, self._normalizer)) for s in subjects}
        found = await self._hints.lookup([k for k in keys.values() if k is not None])
        hinted = found.value if found.is_success else {}
        return [s for s in subjects if keys[id(s)] not in hinted]

    async def _catalog(self) -> list[tuple[str, str]]:
        """Active categories as "Parent › Child", in a stable order."""
        async with self._units.read() as uow:
            found = await uow.categories.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not found.is_success:
            return []
        rows = [c for c in found.value if c.kind is CategoryKind.CATEGORY]
        names = {c.id: c.name for c in rows}
        labelled = [(c.id, f"{names[c.parent_id]} › {c.name}" if c.parent_id in names else c.name)
                    for c in rows if c.parent_id is None or c.parent_id in names]
        return sorted(labelled, key=lambda pair: pair[1].casefold())

    @staticmethod
    def _apply(movement: NewMovement, n: int, chosen: dict[tuple[int, int | None], str]) -> NewMovement:
        if movement.items:
            items: list[NewItem] = [dataclasses.replace(item, suggested_category_id=chosen[(n, i)])
                                    if (n, i) in chosen else item for i, item in enumerate(movement.items)]
            return dataclasses.replace(movement, items=items)
        if (n, None) in chosen:
            return dataclasses.replace(movement, suggested_category_id=chosen[(n, None)])
        return movement

"""Classification and hint commands (operations.md §3, §5)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Literal

from app.application.operations.command_policy import CommandPolicy, Runner
from app.domain.models.enums import ReviewKind, ValueSource


@dataclass(frozen=True, kw_only=True)
class Classification:
    """The category and/or tags of one product line, or of a movement without products (FR-CLS-3).
    `None` leaves that part unchanged; `tag_ids=[]` removes every tag."""

    record_type: Literal["item", "movement"]
    record_id: str
    category_id: str | None = None
    tag_ids: list[str] | None = None
    source: ValueSource = ValueSource.USER_CONFIRMED   # agent: hint, agent_judgment, or user_stated (relayed)


@dataclass(frozen=True, kw_only=True)
class ClassifyCommand:
    """Sets categories and tags from the active catalog only (INV-7). When the owner gives or confirms one,
    the hint is upserted in the same operation (FR-CLS-4, FR-CLS-8)."""

    name: ClassVar[str] = "classify"
    classifications: list[Classification]


@dataclass(frozen=True, kw_only=True)
class UpdateHintCommand:
    """Changes a hint's category (`hint_id`), or upserts a merchant hint ("Amazon is mostly home stuff",
    `merchant`). Never touches a record (FR-CLS-6, INV-6). From the agent, always a proposal (FR-CLS-4)."""

    name: ClassVar[str] = "update_hint"
    policy: ClassVar[CommandPolicy] = CommandPolicy(creates_structure=True)
    category_id: str
    hint_id: str | None = None
    merchant: str | None = None


@dataclass(frozen=True, kw_only=True)
class DeleteHintCommand:
    """Deletes a hint (soft, undoable). Records classified with it keep their category (FR-CLS-6, INV-6)."""

    name: ClassVar[str] = "delete_hint"
    policy: ClassVar[CommandPolicy] = CommandPolicy(creates_structure=True)
    hint_id: str


@dataclass(frozen=True, kw_only=True)
class StoreHintEmbeddingsCommand:
    """Bookkeeping (DL-78): the vectors of hint texts, for similar-item suggestions. System actor only;
    changes only `embedding_json` of hints, never a record (INV-6)."""

    name: ClassVar[str] = "store_hint_embeddings"
    policy: ClassVar[CommandPolicy] = CommandPolicy(runner=Runner.SYSTEM)
    embeddings: dict[str, str]   # hint id → JSON text {"model": …, "vector": […]}


@dataclass(frozen=True, kw_only=True)
class CreateEquivalenceGroupCommand:
    """Groups product texts the owner says are the same product ("all my milk", FR-CLS-9). Never by name
    similarity on its own: from the agent it is always an `equivalence_proposal` the owner confirms."""

    name: ClassVar[str] = "create_equivalence_group"
    policy: ClassVar[CommandPolicy] = CommandPolicy(creates_structure=True, proposal_kind=ReviewKind.EQUIVALENCE_PROPOSAL)
    group_name: str
    item_texts: list[str]   # product texts as printed; stored normalized


@dataclass(frozen=True, kw_only=True)
class UpdateEquivalenceGroupCommand:
    """The owner renames a group or changes its product texts (DL-122). Records never change (FR-CLS-9)."""

    name: ClassVar[str] = "update_equivalence_group"
    policy: ClassVar[CommandPolicy] = CommandPolicy(creates_structure=True)
    equivalence_group_id: str
    group_name: str | None = None
    item_texts: list[str] | None = None   # the full new list, as printed; stored normalized


@dataclass(frozen=True, kw_only=True)
class DeleteEquivalenceGroupCommand:
    """Removes a group (soft, undoable): FR-CLS-9 groups are reversible. Products and records don't change.
    From the agent, always a proposal."""

    name: ClassVar[str] = "delete_equivalence_group"
    policy: ClassVar[CommandPolicy] = CommandPolicy(creates_structure=True)
    equivalence_group_id: str

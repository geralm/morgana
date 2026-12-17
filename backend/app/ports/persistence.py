"""Persistence ports (ports.md §Persistence). Only the operations layer writes (INV-5)."""
from __future__ import annotations

from types import TracebackType
from typing import Protocol, TypeVar

from app.domain.models.access import Owner, Session, User, UserIdentity
from app.domain.models.account import Account
from app.domain.models.audit import AuditEntry, OperationGroup
from app.domain.models.category import Category
from app.domain.models.classification import EquivalenceGroup, EquivalenceMember, Hint
from app.domain.models.conversation import Conversation, ConversationMessage
from app.domain.models.document import Document, Evidence, UnprocessedItem
from app.domain.models.filter import Filter
from app.domain.models.meta import Meta
from app.domain.models.movement import Item, ItemTag, Link, Movement, MovementTag, ReceiptDiscount
from app.domain.models.plan import Plan
from app.domain.models.review import ReviewItem
from app.domain.models.settings import Settings
from app.domain.models.usage import TurnMetric, UsageRecord
from app.shared.result import ErrorDetail, Result

T = TypeVar("T")


class IReadRepository(Protocol[T]):
    async def get(self, id: str) -> Result[T | None, ErrorDetail]: ...

    async def find(
        self, where: Filter, order_by: list[str] | None = None, limit: int | None = None, offset: int = 0
    ) -> Result[list[T], ErrorDetail]:
        """`order_by`: field names, `-name` for descending. Without it, rows come back by id."""
        ...


class IRepository(IReadRepository[T], Protocol[T]):
    async def add(self, entity: T) -> Result[None, ErrorDetail]: ...

    async def update(self, entity: T) -> Result[None, ErrorDetail]:
        """The caller has already bumped `version`."""
        ...

    async def remove(self, id: str) -> Result[None, ErrorDetail]:
        """Physical delete: ONLY used by purge (INV-8)."""
        ...


class IAppendOnlyRepository(Protocol[T]):
    async def append(self, entity: T) -> Result[None, ErrorDetail]: ...

    async def find(
        self, where: Filter, order_by: list[str] | None = None, limit: int | None = None, offset: int = 0
    ) -> Result[list[T], ErrorDetail]: ...

    async def redact(self, ids: list[str]) -> Result[None, ErrorDetail]:
        """Purge only (INV-8): replaces before/after with `{"purged": true}`."""
        ...


class ISettingsRepository(Protocol):
    async def get(self) -> Result[Settings | None, ErrorDetail]: ...

    async def save(self, settings: Settings) -> Result[None, ErrorDetail]: ...


class IMetaRepository(Protocol):
    async def get(self) -> Result[Meta, ErrorDetail]: ...


class IReadOnlyUnitOfWork(Protocol):
    """Same repositories as `IUnitOfWork`, without writes or commit (query engine, read tools)."""

    accounts: IReadRepository[Account]
    categories: IReadRepository[Category]
    documents: IReadRepository[Document]
    evidence: IReadRepository[Evidence]
    movements: IReadRepository[Movement]
    items: IReadRepository[Item]
    receipt_discounts: IReadRepository[ReceiptDiscount]
    links: IReadRepository[Link]
    item_tags: IReadRepository[ItemTag]          # DL-13
    movement_tags: IReadRepository[MovementTag]  # DL-13
    equivalences: IReadRepository[EquivalenceGroup]
    equivalence_members: IReadRepository[EquivalenceMember]
    hints: IReadRepository[Hint]
    review_items: IReadRepository[ReviewItem]
    unprocessed: IReadRepository[UnprocessedItem]
    plans: IReadRepository[Plan]
    audit: IAppendOnlyRepository[AuditEntry]
    operation_groups: IReadRepository[OperationGroup]
    messages: IReadRepository[ConversationMessage]
    conversations: IReadRepository[Conversation]
    owner: IReadRepository[Owner]          # before DL-173
    users: IReadRepository[User]           # DL-41, DL-173: written without audit
    identities: IReadRepository[UserIdentity]
    sessions: IReadRepository[Session]
    usage: IReadRepository[UsageRecord]
    turn_metrics: IReadRepository[TurnMetric]
    settings: ISettingsRepository
    meta: IMetaRepository

    async def __aenter__(self) -> "IReadOnlyUnitOfWork": ...

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None: ...


class IUnitOfWork(Protocol):
    """One atomic write (NFR-3). Leaving without `commit()` discards everything."""

    accounts: IRepository[Account]
    categories: IRepository[Category]
    documents: IRepository[Document]
    evidence: IRepository[Evidence]
    movements: IRepository[Movement]
    items: IRepository[Item]
    receipt_discounts: IRepository[ReceiptDiscount]
    links: IRepository[Link]
    item_tags: IRepository[ItemTag]          # DL-13
    movement_tags: IRepository[MovementTag]  # DL-13
    equivalences: IRepository[EquivalenceGroup]
    equivalence_members: IRepository[EquivalenceMember]
    hints: IRepository[Hint]
    review_items: IRepository[ReviewItem]
    unprocessed: IRepository[UnprocessedItem]
    plans: IRepository[Plan]
    audit: IAppendOnlyRepository[AuditEntry]
    operation_groups: IRepository[OperationGroup]
    messages: IRepository[ConversationMessage]
    conversations: IRepository[Conversation]
    owner: IRepository[Owner]          # before DL-173; read only by OwnerToUserMove
    users: IRepository[User]           # DL-41, DL-173: written without audit
    identities: IRepository[UserIdentity]
    sessions: IRepository[Session]
    usage: IRepository[UsageRecord]
    turn_metrics: IRepository[TurnMetric]
    settings: ISettingsRepository
    meta: IMetaRepository

    async def __aenter__(self) -> "IUnitOfWork": ...

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        """Rolls back anything not committed."""
        ...

    async def commit(self) -> Result[int, ErrorDetail]:
        """Writes everything; increments `meta.data_version` when financial data changed (DL-41). Returns it."""
        ...


class IUnitOfWorkFactory(Protocol):
    """Opens units of work (DL-25)."""

    def begin(self) -> IUnitOfWork: ...

    def read(self) -> IReadOnlyUnitOfWork: ...

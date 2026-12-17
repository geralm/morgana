"""Read views (ports.md §Persistence): the few tables a single-area reader may open.

A reader that takes `IReadViews[IPlanReads]` can only read plans; any `IUnitOfWorkFactory` satisfies it,
because its read-only unit of work has every table. Writers keep the full `IUnitOfWork` (INV-5).
"""
from __future__ import annotations

from types import TracebackType
from typing import Protocol, TypeVar

from app.domain.models.audit import AuditEntry, OperationGroup
from app.domain.models.document import Document, UnprocessedItem
from app.domain.models.plan import Plan
from app.domain.models.usage import UsageRecord
from app.ports.persistence import IAppendOnlyRepository, IReadRepository, ISettingsRepository

V_co = TypeVar("V_co", covariant=True)


class IReadViews(Protocol[V_co]):
    """Opens a read view of type `V_co`."""

    def read(self) -> V_co: ...


class _ReadView(Protocol):
    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None: ...


class IPlanReads(_ReadView, Protocol):
    @property
    def plans(self) -> IReadRepository[Plan]: ...

    async def __aenter__(self) -> IPlanReads: ...


class ISettingsReads(_ReadView, Protocol):
    @property
    def settings(self) -> ISettingsRepository: ...

    async def __aenter__(self) -> ISettingsReads: ...


class IUsageReads(_ReadView, Protocol):
    @property
    def settings(self) -> ISettingsRepository: ...

    @property
    def usage(self) -> IReadRepository[UsageRecord]: ...

    async def __aenter__(self) -> IUsageReads: ...


class IHistoryReads(_ReadView, Protocol):
    """The audit trail and its operation groups (FR-EDT-3)."""

    @property
    def audit(self) -> IAppendOnlyRepository[AuditEntry]: ...

    @property
    def operation_groups(self) -> IReadRepository[OperationGroup]: ...

    async def __aenter__(self) -> IHistoryReads: ...


class IUnprocessedReads(_ReadView, Protocol):
    """The unprocessed list and the documents it points to (FR-ERR-2)."""

    @property
    def documents(self) -> IReadRepository[Document]: ...

    @property
    def unprocessed(self) -> IReadRepository[UnprocessedItem]: ...

    async def __aenter__(self) -> IUnprocessedReads: ...

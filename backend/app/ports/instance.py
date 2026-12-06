from __future__ import annotations

from typing import Protocol

from app.domain.models.enums import PersistenceKind
from app.shared.result import ErrorDetail, Result


class IInstanceStore(Protocol):
    """Which store this instance uses, chosen once at setup (DL-37), and opening it.

    No store is opened before the choice is made, so nothing is written before setup.
    """

    def chosen(self) -> Result[PersistenceKind | None, ErrorDetail]:
        """The recorded choice, or None before setup."""
        ...

    def choose_and_open(self, requested: PersistenceKind) -> Result[PersistenceKind, ErrorDetail]:
        """Records `requested` unless a choice exists (an existing choice wins), opens that store, returns it."""
        ...

    def open_chosen(self) -> Result[bool, ErrorDetail]:
        """Opens the recorded store at server start. False when nothing was chosen yet."""
        ...

    def is_open(self) -> bool: ...


class IInstanceEraser(Protocol):
    """Account purge only (operations.md §7 scope `account`, FR-DEL-1): closes the store and deletes everything the
    instance holds (store, instance choice, saved secrets, files, traces), so the next start is first-launch setup."""

    def erase(self) -> Result[None, ErrorDetail]: ...


class IDataSetAside(Protocol):
    """Restore from Settings (DL-157): the current data (store, stored files, traces) is moved aside, not deleted, so a
    restore that fails while writing can put it back. Kept in place: the instance choice, secrets and the key."""

    def put_aside(self) -> Result[None, ErrorDetail]: ...

    def bring_back(self) -> Result[None, ErrorDetail]: ...

    def discard(self) -> None: ...

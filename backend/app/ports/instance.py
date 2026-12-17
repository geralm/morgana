from __future__ import annotations

from typing import Protocol

from app.shared.result import ErrorDetail, Result


class IInstanceStore(Protocol):
    """The instance's SQLite store (DL-37, DL-158): created at setup, opened at every start after that.

    No store exists before setup, so nothing is written before it.
    """

    def exists(self) -> Result[bool, ErrorDetail]:
        """True once setup has created the store (an unfinished setup leaves one without an owner)."""
        ...

    def create_and_open(self) -> Result[None, ErrorDetail]:
        """Opens the store, creating it when it does not exist yet: setup and restore only."""
        ...

    def open_existing(self) -> Result[bool, ErrorDetail]:
        """Opens the store at server start. False when setup has not created one yet."""
        ...

    def is_open(self) -> bool: ...


class IInstanceEraser(Protocol):
    """Account purge only (operations.md §7 scope `account`, FR-DEL-1): closes the store and deletes everything the
    instance holds (store, saved secrets, files, traces), so the next start is first-launch setup."""

    def erase(self) -> Result[None, ErrorDetail]: ...


class IDataSetAside(Protocol):
    """Restore from Settings (DL-157): the current data (store, stored files, traces) is moved aside, not deleted, so a
    restore that fails while writing can put it back. Kept in place: secrets and the key."""

    def put_aside(self) -> Result[None, ErrorDetail]: ...

    def bring_back(self) -> Result[None, ErrorDetail]: ...

    def discard(self) -> None: ...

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

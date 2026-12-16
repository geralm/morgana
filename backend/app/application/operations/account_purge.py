from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.application.operations.context import Context
from app.domain.models.enums import Actor, Lifecycle
from app.domain.models.filter import Filter
from app.ports.instance import IInstanceEraser
from app.ports.persistence import IUnitOfWorkFactory
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app.purge")


@dataclass(frozen=True)
class PurgePreview:
    """What the confirmation shows before anything is deleted (operations.md §7: a summary with counts)."""

    id: str
    scope: str
    movements: int
    documents: int
    messages: int
    expires_at: datetime


class AccountPurge:
    """Permanent deletion of the whole account (operations.md §7 scope `account`, FR-DEL-1, FR-DEL-2, DL-152).

    `prepare` gives a summary and an id; only `confirm` deletes, and only for the owner acting in the app
    (`Actor.USER_DASHBOARD`): no agent tool reaches it, in any mode. The owner must type the word DELETE (or BORRAR).
    Everything goes, audit included, so the only trace left is one content-free log line (FR-DEL-4)."""

    WORDS = frozenset({"DELETE", "BORRAR"})
    VALID_FOR = timedelta(minutes=10)

    def __init__(self, units: IUnitOfWorkFactory, eraser: IInstanceEraser, clock: Clock, ids: IdGenerator,
                 busy: Callable[[], bool], after: Callable[[], None]) -> None:
        self._units = units
        self._eraser = eraser
        self._clock = clock
        self._ids = ids
        self._busy = busy
        self._after = after
        self._pending: PurgePreview | None = None

    async def prepare(self) -> Result[PurgePreview, ErrorDetail]:
        active = Filter.where(lifecycle=Lifecycle.ACTIVE)
        async with self._units.read() as uow:
            movements = await uow.movements.find(active)
            documents = await uow.documents.find(Filter.all())
            messages = await uow.messages.find(Filter.all())
        for found in (movements, documents, messages):
            if not found.is_success:
                return found.propagate()  # type: ignore[return-value]
        self._pending = PurgePreview(self._ids.new_id(), "account", len(movements.value), len(documents.value),
                                     len(messages.value), self._clock.now() + self.VALID_FOR)
        return Result.ok(self._pending)

    async def confirm(self, purge_id: str, typed: str, ctx: Context) -> Result[None, ErrorDetail]:
        if ctx.actor is not Actor.USER_DASHBOARD:   # FR-DEL-2: the agent can never execute it
            return Result.fail(ErrorType.UNAUTHORIZED, ErrorDetail(
                "owner_only", "Only the owner can delete the account, from the app."))
        pending = self._pending
        if pending is None or pending.id != purge_id or self._clock.now() > pending.expires_at:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "purge_expired", "This confirmation is no longer valid. Start again."))
        if typed.strip() not in self.WORDS:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "confirmation_mismatch", "Type the word exactly to confirm.", {"fields": {"confirm": "mismatch"}}))
        if self._busy():
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "busy", "The assistant is still working. Try again in a moment."))
        async with self._units.begin():   # holds the store lock: no other read or write runs while it is erased
            erased = self._eraser.erase()
        if not erased.is_success:
            return erased.propagate()
        self._pending = None
        self._after()
        _logger.info("account_purged")   # FR-DEL-4: the only trace, with no content
        return Result.ok(None)

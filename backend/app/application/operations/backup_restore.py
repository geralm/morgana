from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import IO, Any

from app.application.export.backup_reader import BackupContents, BackupReader
from app.application.export.backup_tables import BackupTables
from app.application.operations.context import Context
from app.domain.models.access import Owner, Session
from app.domain.models.enums import Actor, Lifecycle, PersistenceKind
from app.domain.models.filter import Filter
from app.domain.models.meta import Meta
from app.ports.instance import IDataSetAside, IInstanceEraser, IInstanceStore
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.security import IPasswordHasher
from app.ports.storage import IStorageProvider
from app.shared.clock import Clock
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result

_logger = logging.getLogger("app.restore")

Opener = Callable[[], IO[bytes]]


@dataclass(frozen=True)
class RestorePreview:
    """What a backup holds against what it would replace, shown before confirming (DL-157)."""

    id: str
    created_at: str | None
    backup: dict[str, int]
    current: dict[str, int]
    expires_at: datetime


@dataclass
class _Pending:
    preview: RestorePreview
    contents: BackupContents
    opener: Opener
    cleanup: Callable[[], None]


class BackupRestore:
    """Restores a backup made by `FullExport` to the exact state it holds (NFR-7, DL-157): every table row as it was
    stored and every original file (encrypted again with this instance's key). The whole backup is checked first
    (`BackupReader`); nothing is replaced before that.

    - At first setup (`at_setup`): into the store the owner picks, with a new password; logs the owner in.
    - From Settings (`prepare`, then `confirm`): owner only, acting in the app (never an agent tool, any mode), with
      the word RESTORE (or RESTAURAR) typed. The current data is set aside, the backup written, and the old data
      deleted only once the restore succeeded; if writing fails, the old data is put back. The owner, the sessions,
      the store choice and the saved API keys stay.
    Records are written as they were in the backup, not as new operations: the backup's own audit history comes back
    with them (undo keeps working on it), so no audit entry is added; one content-free log line records it."""

    WORDS = frozenset({"RESTORE", "RESTAURAR"})
    VALID_FOR = timedelta(minutes=30)
    MIN_PASSWORD_LENGTH = 8

    def __init__(self, units: IUnitOfWorkFactory, instance: IInstanceStore, eraser: IInstanceEraser,
                 aside: IDataSetAside, storage: IStorageProvider, reader: BackupReader, hasher: IPasswordHasher,
                 clock: Clock, ids: IdGenerator, busy: Callable[[], bool], after: Callable[[], None]) -> None:
        self._units = units
        self._instance = instance
        self._eraser = eraser
        self._aside = aside
        self._storage = storage
        self._reader = reader
        self._hasher = hasher
        self._clock = clock
        self._ids = ids
        self._busy = busy
        self._after = after
        self._pending: _Pending | None = None

    # ---- first setup -----------------------------------------------------------------------------------------------

    async def at_setup(self, opener: Opener, password: str, persistence: PersistenceKind,
                       set_up: Callable[[], Any]) -> Result[None, ErrorDetail]:
        if len(password) < self.MIN_PASSWORD_LENGTH or not password.strip():
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "invalid_input", "The password needs at least 8 characters.", {"fields": {"password": "too_short"}}))
        if await set_up():
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("already_set_up", "The instance is already set up."))
        read = await asyncio.to_thread(self._reader.read, opener)
        if not read.is_success:
            return read.propagate()
        chosen = self._instance.chosen()
        if not chosen.is_success:
            return chosen.propagate()
        if chosen.value is not None:   # an unfinished setup left a store behind (no owner yet): start clean
            erased = self._eraser.erase()
            if not erased.is_success:
                return erased.propagate()
        opened = self._instance.choose_and_open(persistence)
        if not opened.is_success:
            return opened.propagate()
        owner = Owner(id=self._ids.new_id(), password_hash=await asyncio.to_thread(self._hasher.hash, password),
                      created_at=self._clock.now())
        written = await self._write(read.value, opener, owner, [])
        if not written.is_success:
            self._eraser.erase()   # back to an empty instance, so setup can be tried again
            return written
        _logger.info("backup_restored", extra={"fields": {"at": "setup"}})
        return Result.ok(None)

    # ---- from Settings ---------------------------------------------------------------------------------------------

    async def prepare(self, opener: Opener, cleanup: Callable[[], None]) -> Result[RestorePreview, ErrorDetail]:
        read = await asyncio.to_thread(self._reader.read, opener)
        if not read.is_success:
            cleanup()
            return read
        current = await self._current_counts()
        if not current.is_success:
            cleanup()
            return current
        self._drop_pending()
        contents = read.value
        preview = RestorePreview(self._ids.new_id(), contents.created_at, self._counts(contents), current.value,
                                 self._clock.now() + self.VALID_FOR)
        self._pending = _Pending(preview, contents, opener, cleanup)
        return Result.ok(preview)

    async def confirm(self, restore_id: str, typed: str, ctx: Context) -> Result[None, ErrorDetail]:
        if ctx.actor is not Actor.USER_DASHBOARD:
            return Result.fail(ErrorType.UNAUTHORIZED, ErrorDetail(
                "owner_only", "Only the owner can restore a backup, from the app."))
        pending = self._pending
        if pending is None or pending.preview.id != restore_id or self._clock.now() > pending.preview.expires_at:
            return Result.fail(ErrorType.CONFLICT, ErrorDetail(
                "restore_expired", "This restore is no longer valid. Choose the backup again."))
        if typed.strip() not in self.WORDS:
            return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail(
                "confirmation_mismatch", "Type the word exactly to confirm.", {"fields": {"confirm": "mismatch"}}))
        if self._busy():
            return Result.fail(ErrorType.CONFLICT, ErrorDetail("busy", "The assistant is still working. Try again in a moment."))
        async with self._units.read() as uow:
            owners = await uow.owner.find(Filter.all())
            sessions = await uow.sessions.find(Filter.all())
        for found in (owners, sessions):
            if not found.is_success:
                return found.propagate()
        async with self._units.begin():   # the store lock: nothing reads or writes while the data is set aside
            aside = self._aside.put_aside()
        if not aside.is_success:
            self._instance.open_chosen()
            return aside
        opened = self._instance.open_chosen()
        written = await self._write(pending.contents, pending.opener, owners.value[0] if owners.value else None,
                                    sessions.value) if opened.is_success else opened
        if not written.is_success:
            back = self._aside.bring_back()
            self._instance.open_chosen()
            return written if back.is_success else back
        self._aside.discard()
        self._drop_pending()
        self._after()
        _logger.info("backup_restored", extra={"fields": {"at": "settings"}})
        return Result.ok(None)

    # ---- writing ---------------------------------------------------------------------------------------------------

    async def _write(self, contents: BackupContents, opener: Opener, owner: Owner | None,
                     sessions: list[Session]) -> Result[None, ErrorDetail]:
        """Every row into the (empty) store in one commit, then every original file into storage."""
        async with self._units.begin() as uow:
            for table in BackupTables.ALL:
                if table.attribute == "meta":
                    continue
                repository = getattr(uow, table.attribute)
                for record in contents.rows[table.attribute]:
                    added = await (repository.save(record) if table.single
                                   else repository.append(record) if table.attribute == "audit"
                                   else repository.add(record))
                    if not added.is_success:
                        return added.propagate()
            for record, repository in [(owner, uow.owner)] + [(s, uow.sessions) for s in sessions]:
                if record is not None:
                    added = await repository.add(record)
                    if not added.is_success:
                        return added.propagate()
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        async with self._units.begin() as uow:   # the backup's counters exactly (a meta-only commit adds nothing)
            saved = await uow.meta.save(contents.rows["meta"][0] if contents.rows["meta"] else Meta())
            if not saved.is_success:
                return saved.propagate()
            committed = await uow.commit()
            if not committed.is_success:
                return committed.propagate()
        for file in contents.files:
            data = await asyncio.to_thread(self._reader.file_bytes, opener, file)
            if not data.is_success:
                return data.propagate()
            stored = await self._storage.put(file.storage_key, data.value, file.mime_type)
            if not stored.is_success:
                return stored.propagate()
        return Result.ok(None)

    async def _current_counts(self) -> Result[dict[str, int], ErrorDetail]:
        active = Filter.where(lifecycle=Lifecycle.ACTIVE)
        async with self._units.read() as uow:
            movements = await uow.movements.find(active)
            documents = await uow.documents.find(Filter.all())
            messages = await uow.messages.find(Filter.all())
        for found in (movements, documents, messages):
            if not found.is_success:
                return found.propagate()  # type: ignore[return-value]
        return Result.ok({"movements": len(movements.value), "documents": len(documents.value),
                          "messages": len(messages.value)})

    @staticmethod
    def _counts(contents: BackupContents) -> dict[str, int]:
        return {"movements": sum(1 for m in contents.rows["movements"] if m.lifecycle is Lifecycle.ACTIVE),
                "documents": contents.count("documents"), "messages": contents.count("messages"),
                "files": len(contents.files)}

    def forget(self) -> None:
        """After everything is deleted: a backup waiting to be confirmed goes too."""
        self._drop_pending()

    def _drop_pending(self) -> None:
        if self._pending is not None:
            self._pending.cleanup()
            self._pending = None

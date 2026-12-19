from __future__ import annotations

import datetime as dt
import zoneinfo
from dataclasses import dataclass, field
from typing import Any

from app.application.operations.audited_writer import AuditedWriter
from app.domain.models.account import Account
from app.domain.models.category import Category
from app.domain.models.enums import Actor, Lifecycle, Mode
from app.domain.models.filter import Filter
from app.domain.models.movement import Movement
from app.domain.models.settings import Settings
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.movement_validator import FollowUp, MovementDraft, MovementValidator, ValidationOutcome
from app.ports.persistence import IUnitOfWork
from app.shared.clock import Clock
from app.shared.dataclass_codec import DataclassCodec
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass
class HandlerContext:
    """What a command handler works with inside one unit of work."""

    uow: IUnitOfWork
    writer: AuditedWriter
    settings: Settings | None
    actor: Actor
    mode: Mode
    clock: Clock
    ids: IdGenerator
    codec: DataclassCodec
    validator: MovementValidator
    masker: CardNumberMasker
    follow_ups: list[FollowUp] = field(default_factory=list)
    balanced: set[str] = field(default_factory=set)   # movements validated whose VAL-4 now holds (DL-184)
    report: dict[str, Any] = field(default_factory=dict)   # extra facts for the result (e.g. undo conflicts)
    approved_proposal: bool = False   # running an agent proposal the owner approved (DL-42)

    @property
    def is_owner(self) -> bool:
        return self.actor in (Actor.USER_CHAT, Actor.USER_DASHBOARD)

    def mask(self, text: str | None) -> str | None:
        """INV-10: every free text is masked before storage."""
        return None if text is None else self.masker.mask(text)

    async def require(self, repository: str, id: str) -> Result[Any, ErrorDetail]:
        found = await getattr(self.uow, repository).get(id)
        if not found.is_success:
            return found.propagate()
        if found.value is None:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Record not found.", {"id": id}))
        return found

    async def validate(self, movement: Movement) -> Result[ValidationOutcome, ErrorDetail]:
        """Validates a movement with its stored items, discounts and tags (VAL-1–6) and keeps follow-ups."""
        parts: dict[str, Any] = {}
        for name, repository in (("items", "items"), ("receipt_discounts", "receipt_discounts"),
                                 ("movement_tags", "movement_tags")):
            found = await getattr(self.uow, repository).find(Filter.where(movement_id=movement.id))
            if not found.is_success:
                return found.propagate()
            parts[name] = [p for p in found.value if getattr(p, "lifecycle", Lifecycle.ACTIVE) is Lifecycle.ACTIVE]
        item_ids = {i.id for i in parts["items"]}
        tags = await self.uow.item_tags.find(Filter.all())
        if not tags.is_success:
            return tags.propagate()
        draft = MovementDraft(movement, parts["items"], parts["receipt_discounts"],
                              [t for t in tags.value if t.item_id in item_ids], parts["movement_tags"])
        return await self.validate_draft(draft)

    async def validate_draft(self, draft: MovementDraft) -> Result[ValidationOutcome, ErrorDetail]:
        accounts = await self.accounts()
        if not accounts.is_success:
            return accounts.propagate()
        categories = await self.categories()
        if not categories.is_success:
            return categories.propagate()
        outcome = self.validator.validate_movement(draft, accounts.value, categories.value, self.actor, self.today())
        if outcome.is_success:
            self.follow_ups.extend(outcome.value.follow_ups)
            if self.validator.total_balances(draft):
                self.balanced.add(draft.movement.id)
        return outcome

    async def accounts(self) -> Result[dict[str, Account], ErrorDetail]:
        found = await self.uow.accounts.find(Filter.all())
        return found if not found.is_success else Result.ok({a.id: a for a in found.value})

    async def categories(self) -> Result[dict[str, Category], ErrorDetail]:
        found = await self.uow.categories.find(Filter.all())
        return found if not found.is_success else Result.ok({c.id: c for c in found.value})

    def today(self) -> dt.date:
        """The owner's business date (DL-26): today in the settings time zone, UTC when none is set."""
        if self.settings is None or not self.settings.timezone:
            return self.clock.today()
        return self.local_date(self.clock.now())

    def local_date(self, moment: dt.datetime) -> dt.date:
        """The owner's date of a moment (DL-26): in the settings time zone, UTC when none is set."""
        zone = zoneinfo.ZoneInfo(self.settings.timezone) if self.settings and self.settings.timezone else dt.timezone.utc
        return moment.astimezone(zone).date()

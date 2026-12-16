from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import dataclass, field
from typing import Any

from app.application.operations.commands.bulk import BulkCommand
from app.application.operations.commands.movements import (
    AttachEvidenceCommand,
    NewMovement,
    RegisterMovementsCommand,
)
from app.domain.models.enums import AccountSource, DocumentKind, EvidenceKind, Lifecycle
from app.domain.models.filter import Filter
from app.domain.models.settings import Settings
from app.domain.rules.movement_matcher import MatchKind, MatchSubject, MatchWindow, MovementMatcher
from app.ports.persistence import IReadOnlyUnitOfWork
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.result import ErrorDetail, Result
from app.shared.text_normalizer import TextNormalizer


@dataclass(frozen=True)
class Duplicate:
    movement: NewMovement
    existing_id: str
    rule: str


@dataclass(frozen=True)
class Uncertain:
    movement: NewMovement
    candidate_ids: tuple[str, ...]


@dataclass
class RoutedRegistration:
    """What a `register_movements` becomes after matching (operations.md §4)."""

    register: list[NewMovement] = field(default_factory=list)
    attach: list[AttachEvidenceCommand] = field(default_factory=list)
    uncertain: list[Uncertain] = field(default_factory=list)
    duplicates: list[Duplicate] = field(default_factory=list)

    def command(self) -> Any | None:
        """The writes left to run through the mode rules: register, attach, or both as one group."""
        commands: list[Any] = []
        if self.register:
            commands.append(RegisterMovementsCommand(movements=self.register))
        commands.extend(self.attach)
        if not commands:
            return None
        return commands[0] if len(commands) == 1 else BulkCommand(label="register_movements", commands=commands)

    def report(self) -> dict[str, Any]:
        return {"duplicates": [{"existing_id": d.existing_id, "rule": d.rule} for d in self.duplicates],
                "attached_to": [a.movement_id for a in self.attach],
                "uncertain": [list(u.candidate_ids) for u in self.uncertain],
                "registered": len(self.register)}


class RegistrationMatcher:
    """FR-DUP-1: every movement of a `register_movements` is compared with active movements before anything
    is written. Rules 2–5 come from `MovementMatcher`; rule 1 for text (the same normalized message within
    10 minutes, DL-64) is checked here on the message documents. Reads only."""

    _TEXT_KINDS = (DocumentKind.TEXT, DocumentKind.VOICE)
    _SPOKEN_OR_TYPED = (EvidenceKind.MESSAGE, EvidenceKind.TRANSCRIPT)

    def __init__(self, normalizer: TextNormalizer, window: MatchWindow, currencies: CurrencyCatalog) -> None:
        self._normalizer = normalizer
        self._window = window
        self._currencies = currencies

    async def route(self, command: RegisterMovementsCommand, uow: IReadOnlyUnitOfWork,
                    settings: Settings | None) -> Result[RoutedRegistration, ErrorDetail]:
        exponent = self._currencies.exponent(settings.home_currency) if settings and settings.home_currency else None
        matcher = MovementMatcher(self._normalizer, self._window,
                                  exponent.value if exponent is not None and exponent.is_success else 2)
        movements = await uow.movements.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not movements.is_success:
            return movements.propagate()
        evidence = await uow.evidence.find(Filter.all())
        if not evidence.is_success:
            return evidence.propagate()
        documents = await uow.documents.find(Filter.all())
        if not documents.is_success:
            return documents.propagate()
        docs = {d.id: d for d in documents.value}
        items = await uow.items.find(Filter.where(lifecycle=Lifecycle.ACTIVE))
        if not items.is_success:
            return items.propagate()
        products: dict[str, list[str]] = {}
        for item in sorted(items.value, key=lambda i: i.position):
            products.setdefault(item.movement_id, []).append(self._normalizer.normalize(item.original_text))
        from_document = {e.movement_id for e in evidence.value
                         if e.kind in (EvidenceKind.PHOTO, EvidenceKind.DOCUMENT_TEXT)}
        existing = [MatchSubject(m.type, m.amount_minor, m.date, m.merchant, m.account_id,
                                 m.account_source is not AccountSource.DEFAULT, m.id in from_document, m.id,
                                 frozenset(m.separate_from_json), tuple(products.get(m.id, ())))
                    for m in movements.value]
        active_ids = {m.id for m in movements.value}
        routed = RoutedRegistration()
        for new in command.movements:
            resend = self._text_resend(new, docs, evidence.value, active_ids)
            if resend is not None:
                routed.duplicates.append(Duplicate(new, resend, "FR-DUP-2"))
                continue
            subject = MatchSubject(
                new.type, new.amount_minor, new.date, new.merchant, new.account_id,
                new.account_id is not None and new.account_source is not AccountSource.DEFAULT,
                any(e.kind in (EvidenceKind.PHOTO, EvidenceKind.DOCUMENT_TEXT) for e in new.evidence),
                separate_from=frozenset(new.separate_from),
                products=tuple(self._normalizer.normalize(i.original_text) for i in new.items))
            verdict = matcher.match(subject, existing)
            if verdict.kind is MatchKind.DUPLICATE:
                routed.duplicates.append(Duplicate(new, verdict.candidate_ids[0], verdict.rule or "FR-DUP-2"))
            elif verdict.kind is MatchKind.EXACT:
                routed.attach.append(AttachEvidenceCommand(movement_id=verdict.candidate_ids[0], incoming=new))
            elif verdict.kind is MatchKind.UNCERTAIN:
                routed.uncertain.append(Uncertain(new, verdict.candidate_ids))
            else:
                routed.register.append(new)
        return Result.ok(routed)

    def _text_key(self, document: Any) -> str | None:
        """The hash of the normalized text: a text document's `sha256` already is; a voice note's `sha256` is of
        its audio, so the key is computed from its transcript."""
        if document is None or document.kind not in self._TEXT_KINDS:
            return None
        if document.kind is DocumentKind.TEXT:
            return document.sha256
        text = getattr(document, "text", None)
        return hashlib.sha256(self._normalizer.normalize(text).encode()).hexdigest() if text else None

    def _text_resend(self, new: NewMovement, docs: dict[str, Any], evidence: list[Any],
                     active: set[str]) -> str | None:
        """Rule 1 for text: the same normalized message sent again within the window, whose earlier copy
        already registered a movement → that movement. A voice note's transcript counts as text (DL-97), so
        "lunch 12 euros" typed and then said is the same message."""
        window = dt.timedelta(minutes=self._window.text_resend_minutes)
        for row in new.evidence:
            if row.kind not in self._SPOKEN_OR_TYPED:
                continue
            this = docs.get(row.document_id)
            key = self._text_key(this)
            if key is None:
                continue
            for earlier in docs.values():
                if (earlier.id == this.id or self._text_key(earlier) != key
                        or not dt.timedelta(0) <= this.received_at - earlier.received_at <= window):
                    continue
                registered = next((e.movement_id for e in evidence
                                   if e.document_id == earlier.id and e.movement_id in active), None)
                if registered is not None:
                    return registered
        return None

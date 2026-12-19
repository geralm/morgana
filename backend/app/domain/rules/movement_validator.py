from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.domain.models.account import Account
from app.domain.models.category import Category
from app.domain.models.enums import (
    Actor,
    CategoryKind,
    Lifecycle,
    LinkKind,
    MovementType,
    ReviewKind,
    ValueStatus,
)
from app.domain.models.movement import Item, ItemTag, Movement, MovementTag, ReceiptDiscount
from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class FollowUp:
    """A review item the write must open, without blocking it (VAL-3 per DL-6, VAL-4)."""

    kind: ReviewKind
    rule: str
    subject: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ValidationOutcome:
    """The write is valid; `follow_ups` lists review items to open alongside it."""

    follow_ups: tuple[FollowUp, ...] = ()


@dataclass(frozen=True)
class Violation:
    rule: str
    field: str
    message: str


@dataclass(frozen=True)
class MovementDraft:
    """A movement as it would be after the write, with its parts (for VAL-4, VAL-5)."""

    movement: Movement
    items: Sequence[Item] = ()
    receipt_discounts: Sequence[ReceiptDiscount] = ()
    item_tags: Sequence[ItemTag] = ()
    movement_tags: Sequence[MovementTag] = ()


class MovementValidator:
    """Validation rules VAL-1 to VAL-6 and INV-1, INV-7 (requirements.md §9.3, §4.3).

    Pure: receives everything it needs (accounts, categories, today's date) and
    returns either a `ValidationOutcome` or a failed Result whose code is the
    first violated rule ID. VAL-7 (reject the whole write) is applied by the
    operations layer, which writes nothing when this fails.
    """

    DATE_PAST_LIMIT_DAYS = 365  # VAL-3, DL-6
    _USER_ACTORS = frozenset({Actor.USER_CHAT, Actor.USER_DASHBOARD})

    # ---- movements -----------------------------------------------------------

    def validate_movement(
        self,
        draft: MovementDraft,
        accounts: Mapping[str, Account],
        categories: Mapping[str, Category],
        actor: Actor,
        today: dt.date,
    ) -> Result[ValidationOutcome, ErrorDetail]:
        violations: list[Violation] = []
        movement = draft.movement
        violations += self._check_values_not_invented(movement)
        violations += self._check_amounts(draft)
        violations += self._check_accounts(movement, accounts)
        violations += self._check_categories(draft, categories)
        if violations:
            return self._fail(violations)

        follow_ups: list[FollowUp] = []
        date_follow_up = self._check_date(movement, actor, today)
        if date_follow_up is not None:
            follow_ups.append(date_follow_up)
        total_follow_up = self._check_total(draft)
        if total_follow_up is not None:
            follow_ups.append(total_follow_up)
        return Result.ok(ValidationOutcome(tuple(follow_ups)))

    def _check_values_not_invented(self, movement: Movement) -> list[Violation]:
        """FR-EXT-4 / rule 4: an empty required value is `pending`, and a `pending` value is empty."""
        violations: list[Violation] = []
        for name, value, status in (
            ("date", movement.date, movement.date_status),
            ("amount_minor", movement.amount_minor, movement.amount_status),
        ):
            if value is None and status is not ValueStatus.PENDING:
                violations.append(Violation("FR-EXT-4", name, "A missing value must be marked pending."))
            if value is not None and status is ValueStatus.PENDING:
                violations.append(Violation("FR-EXT-4", name, "A pending value must be empty."))
        if movement.type_status is ValueStatus.PENDING:
            # FR-EXT-5: a movement whose type is unclear is not registered.
            violations.append(Violation("FR-EXT-5", "type", "A movement needs a known type."))
        return violations

    def _check_amounts(self, draft: MovementDraft) -> list[Violation]:
        """VAL-1: amounts are non-zero and stored positive; the type gives the direction (DL-7)."""
        violations: list[Violation] = []
        amount = draft.movement.amount_minor
        if amount is not None and amount <= 0:
            violations.append(Violation("VAL-1", "amount_minor", "Amounts must be positive and non-zero."))
        for discount in draft.receipt_discounts:
            if discount.amount_minor <= 0:
                violations.append(Violation("VAL-1", "receipt_discount.amount_minor", "Discounts must be positive."))
        for item in draft.items:
            for name, value in (
                ("unit_price_minor", item.unit_price_minor),
                ("line_total_minor", item.line_total_minor),
                ("discount_minor", item.discount_minor),
            ):
                if value is not None and value < 0:
                    violations.append(Violation("VAL-1", f"item.{name}", "Item amounts cannot be negative."))
        return violations

    def _check_accounts(self, movement: Movement, accounts: Mapping[str, Account]) -> list[Violation]:
        """INV-1, VAL-5 (accounts exist and are active), VAL-6 (transfer between two different accounts)."""
        violations: list[Violation] = []
        account = accounts.get(movement.account_id)
        if account is None or account.lifecycle is not Lifecycle.ACTIVE:
            violations.append(Violation("VAL-5", "account_id", "The account does not exist or is not active."))

        if movement.type is MovementType.TRANSFER:
            counter_id = movement.counter_account_id
            if counter_id is None:
                violations.append(Violation("VAL-6", "counter_account_id", "A transfer needs a second account."))
            else:
                counter = accounts.get(counter_id)
                if counter is None or counter.lifecycle is not Lifecycle.ACTIVE:
                    violations.append(
                        Violation("VAL-5", "counter_account_id", "The account does not exist or is not active.")
                    )
                if counter_id == movement.account_id:
                    violations.append(
                        Violation("VAL-6", "counter_account_id", "A transfer needs two different accounts.")
                    )
        elif movement.counter_account_id is not None:
            violations.append(Violation("INV-1", "counter_account_id", "Only transfers have a second account."))
        return violations

    def _check_categories(self, draft: MovementDraft, categories: Mapping[str, Category]) -> list[Violation]:
        """VAL-5 / INV-7: assigned categories and tags exist in the catalog and are active."""
        violations: list[Violation] = []
        wanted: list[tuple[str, str, CategoryKind]] = []
        if draft.movement.category_id is not None:
            wanted.append(("category_id", draft.movement.category_id, CategoryKind.CATEGORY))
        wanted += [("item.category_id", i.category_id, CategoryKind.CATEGORY) for i in draft.items if i.category_id]
        wanted += [("item_tag.category_id", t.category_id, CategoryKind.TAG) for t in draft.item_tags]
        wanted += [("movement_tag.category_id", t.category_id, CategoryKind.TAG) for t in draft.movement_tags]
        for field_name, category_id, kind in wanted:
            category = categories.get(category_id)
            if category is None or category.lifecycle is not Lifecycle.ACTIVE or category.kind is not kind:
                violations.append(
                    Violation("VAL-5", field_name, f"The {kind.value} does not exist or is not active.")
                )
        return violations

    def _check_date(self, movement: Movement, actor: Actor, today: dt.date) -> FollowUp | None:
        """VAL-3 (DL-6): for non-owner writes, a future date or one older than 365 days opens a `date_check`."""
        if movement.date is None or actor in self._USER_ACTORS:
            return None
        oldest = today - dt.timedelta(days=self.DATE_PAST_LIMIT_DAYS)
        if movement.date > today:
            return FollowUp(ReviewKind.DATE_CHECK, "VAL-3", {"movement_id": movement.id, "reason": "future"})
        if movement.date < oldest:
            return FollowUp(ReviewKind.DATE_CHECK, "VAL-3", {"movement_id": movement.id, "reason": "too_old"})
        return None

    def _check_total(self, draft: MovementDraft) -> FollowUp | None:
        """VAL-4: line totals minus linked and receipt discounts must equal the receipt total.

        A mismatch opens a `total_mismatch` review item; items are still registered.
        Not checked while the total or any line total is missing (pending or not printed).
        """
        if self._total_difference(draft) in (None, 0):
            return None
        return FollowUp(ReviewKind.TOTAL_MISMATCH, "VAL-4", {"movement_id": draft.movement.id, "field": "amount_minor"})

    def total_balances(self, draft: MovementDraft) -> bool:
        """VAL-4 can be checked and holds: an open `total_mismatch` card on this movement has nothing left to ask."""
        return self._total_difference(draft) == 0

    @staticmethod
    def _total_difference(draft: MovementDraft) -> int | None:
        total = draft.movement.amount_minor
        active_items = [i for i in draft.items if i.lifecycle is Lifecycle.ACTIVE]
        if total is None or not active_items or any(i.line_total_minor is None for i in active_items):
            return None
        lines = sum((i.line_total_minor or 0) - (i.discount_minor or 0) for i in active_items)
        discounts = sum(d.amount_minor for d in draft.receipt_discounts if d.lifecycle is Lifecycle.ACTIVE)
        return lines - discounts - total

    # ---- links -----------------------------------------------------------------

    def validate_link(
        self,
        kind: LinkKind,
        source: Movement,
        expense: Movement,
        already_linked_minor: int,
        confirmed_over_limit: bool,
    ) -> Result[ValidationOutcome, ErrorDetail]:
        """A refund or reimbursement linked to an active expense (FR-MOV-2), within its amount (VAL-2, DL-8).

        VAL-2 counts every active link to the expense (DL-30): `already_linked_minor` is the
        sum of the other linked refunds and reimbursements. Not checked while an amount is pending.
        """
        violations: list[Violation] = []
        expected_type = MovementType.REFUND if kind is LinkKind.REFUND_OF else MovementType.REIMBURSEMENT
        if source.type is not expected_type:
            violations.append(Violation("FR-MOV-2", "from_movement_id", f"Only a {expected_type.value} can be linked this way."))
        if expense.type is not MovementType.EXPENSE:
            violations.append(Violation("FR-MOV-2", "to_movement_id", "Refunds and reimbursements link to an expense."))
        if source.lifecycle is not Lifecycle.ACTIVE or expense.lifecycle is not Lifecycle.ACTIVE:
            violations.append(Violation("VAL-5", "movement", "Both movements must be active."))
        if source.id == expense.id:
            violations.append(Violation("FR-MOV-2", "to_movement_id", "A movement cannot be linked to itself."))
        if (
            not confirmed_over_limit
            and source.amount_minor is not None
            and expense.amount_minor is not None
            and already_linked_minor + source.amount_minor > expense.amount_minor
        ):
            violations.append(
                Violation("VAL-2", "amount_minor", "Linked refunds and reimbursements would exceed the expense; confirmation is required.")
            )
        if violations:
            return self._fail(violations)
        return Result.ok(ValidationOutcome())

    # ---- shared ----------------------------------------------------------------

    def _fail(self, violations: list[Violation]) -> Result[ValidationOutcome, ErrorDetail]:
        """VAL-7: reject as `validation_failed` (api.md §1) with the first rule ID in `details.rule`; every violation is
        listed in `details` (no values, AD-21)."""
        first = violations[0]
        return Result.fail(
            ErrorType.VALIDATION_ERROR,
            ErrorDetail(
                code="validation_failed",
                message=first.message,
                details={
                    "rule": first.rule,
                    "violations": [{"rule": v.rule, "field": v.field, "message": v.message} for v in violations],
                },
            ),
        )

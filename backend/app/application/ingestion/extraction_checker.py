from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from decimal import Decimal

from app.application.ingestion.extraction_result import ExtractedItem, ExtractionResult, Read
from app.application.operations.commands.movements import (
    NewEvidence,
    NewItem,
    NewMovement,
    NewReceiptDiscount,
)
from app.domain.models.account import Account
from app.domain.models.enums import (
    AccountSource,
    DocumentType,
    EvidenceKind,
    Lifecycle,
    MovementType,
    PackageSizeUnit,
    ValueStatus,
)
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.currency_detector import CurrencyDetector, CurrencyReading, PrintedAmount
from app.domain.rules.line_total_check import LineTotalCheck
from app.domain.rules.number_text import NumberProblem, NumberText, PrintedAmountReader
from app.domain.rules.printed_date_reader import PrintedDateReader


@dataclass(frozen=True)
class PendingValue:
    """A value left empty and `pending` (FR-EXT-4), with what was printed and why (DL-62)."""

    field: str
    item_position: int | None
    printed: str | None
    problem: NumberProblem | str


@dataclass(frozen=True)
class CheckedExtraction:
    """One receipt or invoice, checked: the movement to register (or None) and what is left to ask."""

    document_type: DocumentType
    movement: NewMovement | None
    pending: list[PendingValue] = field(default_factory=list)
    currency: CurrencyReading | None = None
    card_last4: str | None = None
    account_matched: bool = False


@dataclass(frozen=True)
class CheckContext:
    document_id: str
    evidence_kind: EvidenceKind      # `photo` or `document_text`
    home_currency: str
    exponent: int                    # minor-unit exponent of the home currency
    accounts: list[Account]
    capture_date: dt.date | None = None   # a photo's own date, from the file (DL-161)


class ExtractionChecker:
    """Deterministic `check` node (agents.md §2): `ExtractionResult` → `NewMovement` + pending values.

    Never fills a value (FR-EXT-4, rule 4): every number and date goes through the printed readers
    (DL-56, DL-62), and anything they refuse is stored empty with status `pending`. Card numbers are
    reduced to the last 4 (INV-10); a printed card whose last 4 match an account's `identifier` picks
    that account (FR-EXT-6, AccountSource `document`). A foreign currency (FR-EXT-7) leaves every
    amount pending with the printed total kept in `original_amount_text`. VAL-4 runs when the movement
    is registered (`MovementValidator`). One evidence row per value read (NFR-12, DL-60).
    """

    _PACKAGE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l|ud|uds|un|units?)\b", re.I)
    _UNITS = {"kg": PackageSizeUnit.KG, "g": PackageSizeUnit.G, "ml": PackageSizeUnit.ML, "l": PackageSizeUnit.L,
              "ud": PackageSizeUnit.UNIT, "uds": PackageSizeUnit.UNIT, "un": PackageSizeUnit.UNIT,
              "unit": PackageSizeUnit.UNIT, "units": PackageSizeUnit.UNIT}

    def __init__(self, masker: CardNumberMasker, numbers: NumberText, dates: PrintedDateReader,
                 currencies: CurrencyDetector) -> None:
        self._masker = masker
        self._numbers = numbers
        self._amounts = PrintedAmountReader(numbers)
        self._dates = dates
        self._currencies = currencies
        self._line_total_check = LineTotalCheck()

    def check(self, result: ExtractionResult, ctx: CheckContext) -> CheckedExtraction:
        kind = DocumentType(result.document_type)
        if kind not in (DocumentType.RECEIPT, DocumentType.INVOICE):
            return CheckedExtraction(kind, None)   # statements and non-financial: handled by the caller (DL-58)
        run = _Run(ctx, result.page, self._masker)
        currency = self._currencies.detect(result.currency_printed.value, self._printed_amounts(result),
                                           ctx.home_currency)
        foreign = currency.foreign

        merchant = self._text(result.merchant)
        run.evidence("merchant", result.merchant, None)
        if merchant is None:
            run.pending("merchant", None, result.merchant, "unreadable")

        date = self._dates.read(result.date.value, ctx.home_currency)
        run.evidence("date", result.date, None)
        if date is None and self._unprinted(result.date) and ctx.evidence_kind is EvidenceKind.PHOTO:
            date = self._undated_photo(run, ctx.capture_date)
        if date is None:
            run.pending("date", None, result.date, "unreadable")

        total = self._money(run, "total", None, result.total, foreign, signed=False)

        items: list[NewItem] = []
        reads: list[ExtractedItem] = []
        for item in result.items:
            text = self._text(item.original_text)
            if text is None and not any(r.value for r in (item.line_total, item.unit_price, item.quantity)):
                continue                               # nothing printed: not an item
            position = len(items) + 1
            run.evidence("original_text", item.original_text, position)
            quantity = self._quantity(run, position, item.quantity)
            unit_price = self._money(run, "unit_price", position, item.unit_price, foreign, signed=False, optional=True)
            line_total = self._money(run, "line_total", position, item.line_total, foreign, signed=False)
            discount = self._money(run, "discount", position, item.discount, foreign, signed=True, optional=True)
            size_value, size_unit = self._package(item.package_size)
            reads.append(item)
            items.append(NewItem(
                original_text=text or "",
                quantity=quantity, quantity_status=self._status(quantity, item.quantity),
                unit_price_minor=unit_price, unit_price_status=self._status(unit_price, item.unit_price),
                line_total_minor=line_total, line_total_status=self._status(line_total, item.line_total, required=True),
                discount_minor=abs(discount) if discount is not None else None,
                package_size_value=size_value, package_size_unit=size_unit))

        discounts: list[NewReceiptDiscount] = []
        discount_reads: list[Read] = []
        for read in result.receipt_discounts:
            amount = self._money(run, "receipt_discount", None, read, foreign, signed=True, optional=True)
            if ("receipt_discount", None) in run.by_currency:      # keyed by its place among the discounts
                run.by_currency.discard(("receipt_discount", None))
                run.by_currency.add(("receipt_discount", len(discounts)))
            if amount is not None:
                discount_reads.append(read)
                discounts.append(NewReceiptDiscount(amount_minor=abs(amount),
                                                    original_text=self._masker.mask(read.source_text or read.value or "")))
        if run.by_currency:
            total, items, discounts = self._reconcile(run, total, result.total, items, reads, discounts, discount_reads)

        last4 = self._last4(result.card_last4)
        account = next((a for a in ctx.accounts if last4 and a.lifecycle is Lifecycle.ACTIVE
                        and a.identifier and a.identifier.strip()[-4:] == last4), None)
        if last4:
            run.evidence("account", result.card_last4, None)

        movement = NewMovement(
            type=MovementType.EXPENSE,
            date=date, date_status=ValueStatus.CONFIRMED if date else ValueStatus.PENDING,
            amount_minor=total, amount_status=ValueStatus.CONFIRMED if total is not None else ValueStatus.PENDING,
            original_amount_text=(result.total.value or result.total.source_text) if foreign else None,
            foreign_currency=(currency.code or currency.printed or "?") if foreign else None,
            foreign_as_is_minor=self._as_is(result.total.value, ctx.exponent) if foreign else None,
            account_id=account.id if account else None,
            account_source=AccountSource.DOCUMENT if account else AccountSource.DEFAULT,
            merchant=merchant, merchant_status=ValueStatus.CONFIRMED if merchant else ValueStatus.PENDING,
            items=items, receipt_discounts=discounts, evidence=run.rows)
        return CheckedExtraction(kind, movement, run.pendings, currency, last4, account is not None)

    # ---- values ----------------------------------------------------------------------------------

    @staticmethod
    def _unprinted(read: Read) -> bool:
        return not (read.value or read.source_text)

    @staticmethod
    def _undated_photo(run: _Run, capture_date: dt.date | None) -> dt.date | None:
        """DL-161: a photo with no printed date takes the day it was taken, a value read from the file. Without
        one the date stays pending, and an empty date row marks that the photo was looked at: its card offers the
        day the photo was sent."""
        run.rows.append(NewEvidence(document_id=run.ctx.document_id, kind=EvidenceKind.PHOTO, page=run.page,
                                    field="date", source_text=capture_date.isoformat() if capture_date else None))
        return capture_date

    def _money(self, run: _Run, name: str, position: int | None, read: Read, foreign: bool, *,
               signed: bool, optional: bool = False) -> int | None:
        printed = read.value
        if printed is None and optional:
            return None
        run.evidence(name, read, position)
        if foreign:
            run.pending(name, position, read, "foreign_currency")
            return None
        reading = self._amounts.read(printed, run.ctx.exponent)
        minor = self._amounts.minor(reading)
        if reading.by_currency:
            run.by_currency.add((name, position))
        if minor is None:
            if printed is not None or not optional:
                run.pending(name, position, read, reading.problem or "unreadable")
            return None
        if minor < 0 and not signed:
            run.pending(name, position, read, "negative")
            return None
        return minor

    def _reconcile(self, run: _Run, total: int | None, total_read: Read, items: list[NewItem],
                   reads: list[ExtractedItem], discounts: list[NewReceiptDiscount], discount_reads: list[Read],
                   ) -> tuple[int | None, list[NewItem], list[NewReceiptDiscount]]:
        """DL-184: an amount read as thousands because of the currency ('12,240' CRC) is kept only when the receipt
        adds up: the line totals less their discounts, less the receipt discounts, equal the printed total (VAL-4),
        and each line's quantity × unit price equals its line total. Otherwise each such amount is left empty and
        pending as `ambiguous`, as DL-62 asks, so the owner is asked."""
        lines = [i.line_total_minor for i in items]
        adds_up = total is not None and None not in lines and (
            sum((i.line_total_minor or 0) - (i.discount_minor or 0) for i in items)
            - sum(d.amount_minor for d in discounts) == total)
        lines_agree = all(self._line_total_check.mismatch(i.line_total_minor, i.quantity, i.unit_price_minor) is None
                          for i in items)
        if adds_up and lines_agree:
            return total, items, discounts
        flagged = run.by_currency
        if ("total", None) in flagged:
            total = None
            run.pending("total", None, total_read, "ambiguous")
        checked: list[NewItem] = []
        for position, (item, read) in enumerate(zip(items, reads, strict=True), start=1):
            if ("line_total", position) in flagged:
                item = replace(item, line_total_minor=None, line_total_status=ValueStatus.PENDING)
                run.pending("line_total", position, read.line_total, "ambiguous")
            if ("unit_price", position) in flagged:
                item = replace(item, unit_price_minor=None, unit_price_status=ValueStatus.PENDING)
                run.pending("unit_price", position, read.unit_price, "ambiguous")
            if ("discount", position) in flagged:
                item = replace(item, discount_minor=None)
                run.pending("discount", position, read.discount, "ambiguous")
            checked.append(item)
        kept = []
        for index, (discount, read) in enumerate(zip(discounts, discount_reads, strict=True)):
            if ("receipt_discount", index) in flagged:
                run.pending("receipt_discount", None, read, "ambiguous")
            else:
                kept.append(discount)
        return total, checked, kept

    def _as_is(self, printed: str | None, exponent: int) -> int | None:
        """The foreign total as a plain number for "keep the number as is" (FR-EXT-7); refused → not offered."""
        reading = self._amounts.read(printed, exponent)
        minor = self._amounts.minor(reading)
        return minor if minor is not None and minor > 0 else None

    def _quantity(self, run: _Run, position: int, read: Read) -> Decimal | None:
        if read.value is None:
            return None                                   # not printed: one unit is not assumed
        run.evidence("quantity", read, position)
        reading = self._numbers.read(read.value)
        if reading.value is None or reading.value <= 0:
            run.pending("quantity", position, read, reading.problem or "unreadable")
            return None
        return reading.value

    def _package(self, read: Read) -> tuple[Decimal | None, PackageSizeUnit | None]:
        """Only when printed (FR-EXT-2); a size that is not a plain number + known unit stays empty."""
        match = self._PACKAGE.search(read.value or "")
        if match is None:
            return None, None
        value = self._numbers.read(match.group(1)).value
        return (value, self._UNITS[match.group(2).lower()]) if value is not None else (None, None)

    def _last4(self, read: Read) -> str | None:
        for text in (read.value, read.source_text):
            if text:
                digits = re.sub(r"\D", "", self._masker.mask(text))
                if len(digits) >= 4:
                    return digits[-4:]
        return None

    def _text(self, read: Read) -> str | None:
        value = (read.value or "").strip()
        return self._masker.mask(value) if value else None

    @staticmethod
    def _status(value: object, read: Read, required: bool = False) -> ValueStatus | None:
        if value is not None:
            return ValueStatus.CONFIRMED
        return ValueStatus.PENDING if (read.value is not None or required) else None

    @staticmethod
    def _printed_amounts(result: ExtractionResult) -> list[PrintedAmount]:
        reads: Iterable[Read] = [*(i.line_total for i in result.items), *(i.unit_price for i in result.items)]
        return [PrintedAmount(result.total.value, result.total.source_text, total=True),
                *(PrintedAmount(r.value, r.source_text) for r in reads)]


class _Run:
    """Collects evidence rows and pending values while one result is checked."""

    def __init__(self, ctx: CheckContext, page: int | None, masker: CardNumberMasker) -> None:
        self.ctx = ctx
        self._masker = masker
        self.page = page
        self.rows: list[NewEvidence] = []
        self.pendings: list[PendingValue] = []
        self.by_currency: set[tuple[str, int | None]] = set()   # (field, item position) read as thousands, DL-184

    def evidence(self, name: str, read: Read, position: int | None) -> None:
        text = read.source_text or read.value
        if text:
            self.rows.append(NewEvidence(document_id=self.ctx.document_id, kind=self.ctx.evidence_kind,
                                         item_position=position, page=self.page, field=name,
                                         source_text=self._masker.mask(text)))   # INV-10: a photo is read unmasked

    def pending(self, name: str, position: int | None, read: Read, problem: str) -> None:
        printed = read.value or read.source_text
        self.pendings.append(PendingValue(name, position, self._masker.mask(printed) if printed else None, problem))

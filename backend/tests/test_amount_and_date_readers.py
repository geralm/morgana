"""DL-62 (the owner's NumberText rule) and DL-56: printed numbers and dates are normalized, never guessed.
Anything the readers refuse becomes a pending value the owner is asked about."""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from app.domain.rules.number_text import NumberText, PrintedAmountReader
from app.domain.rules.printed_date_reader import PrintedDateReader


class TestNumberText:
    @pytest.mark.parametrize("printed, value", [
        ("4,19", "4.19"), ("4.19", "4.19"), ("12", "12"), ("12,5", "12.5"),
        ("1.234,50", "1234.50"), ("1,234.50", "1234.50"), ("1 234,50 €", "1234.50"), ("1'234.50", "1234.50"),
        ("1,234,567", "1234567"), ("1.234.567", "1234567"), ("TOTAL 41,98 €", "41.98"),
        ("-2,00", "-2.00"), ("2,00-", "-2.00"), ("¿TOTAL? 4,19", "4.19"), ("4,19 A*", "4.19"),
    ])
    def test_reads_what_is_certain(self, printed, value):
        assert NumberText().read(printed).value == Decimal(value)

    @pytest.mark.parametrize("printed, problem", [
        ("1,234", "ambiguous"), ("1.234", "ambiguous"),          # a thousand or one point two: ask
        ("2 x 2,89", "several_numbers"), ("3 por 1,20", "several_numbers"),
        ("12.3.4", "unreadable"), ("1,23,456", "unreadable"),     # groups must be three digits
        ("?,?9", "unreadable"), ("4,1?", "unreadable"), ("ACEITE 1L ?,?? €", "unreadable"), ("4,\ufffd9", "unreadable"),
        ("", "unreadable"), (None, "unreadable"), ("abc", "unreadable"),
    ])
    def test_refuses_what_is_not_certain(self, printed, problem):
        reading = NumberText().read(printed)
        assert (reading.value, reading.problem) == (None, problem)


class TestPrintedAmountReader:
    @pytest.mark.parametrize("printed, exponent, minor", [
        ("4,19", 2, 419), ("2,5", 2, 250), ("1.234,50", 2, 123450), ("1500", 0, 1500), ("-0,95", 2, -95),
    ])
    def test_minor_units(self, printed, exponent, minor):
        reader = PrintedAmountReader(NumberText())
        assert reader.minor(reader.read(printed, exponent)) == minor

    def test_more_decimals_than_the_currency_is_refused(self):
        assert PrintedAmountReader(NumberText()).read("12,50", 0).problem == "too_many_decimals"
        assert PrintedAmountReader(NumberText()).read("4,199", 3).problem == "ambiguous"   # a 3-decimal currency

    @pytest.mark.parametrize("printed, minor", [("12,240", 1224000), ("¢ 2.220", 222000), ("-1,750", -175000)])
    def test_three_digits_after_one_mark_are_thousands_by_currency(self, printed, minor):
        """DL-184: a 2-decimal currency cannot have 3 decimals; the reading is marked for reconciliation."""
        reading = PrintedAmountReader(NumberText()).read(printed, 2)
        assert (PrintedAmountReader.minor(reading), reading.by_currency) == (minor, True)


class TestPrintedDateReader:
    @pytest.mark.parametrize("printed, currency, date", [
        ("2026-12-05", "USD", (2026, 12, 5)),                      # ISO first
        ("05/12/2026", "EUR", (2026, 12, 5)),                      # ambiguous: day first
        ("05/12/2026", "USD", (2026, 5, 12)),                      # ambiguous: month first for USD
        ("25/12/2026", "USD", (2026, 12, 25)),                     # a part over 12 settles it
        ("12/25/2026", "EUR", (2026, 12, 25)),
        ("05/12/26 18:46", "EUR", (2026, 12, 5)),                  # two-digit year, time ignored
        ("16/10/2618:46", "EUR", (2026, 10, 16)),                  # time glued to the year
        ("5 dic 2026", "EUR", (2026, 12, 5)), ("5 de diciembre de 2026", "EUR", (2026, 12, 5)),
        ("Dec 5, 2026", "USD", (2026, 12, 5)), ("5 décembre 2026", "EUR", (2026, 12, 5)),
    ])
    def test_reads_printed_dates(self, printed, currency, date):
        assert PrintedDateReader().read(printed, currency) == dt.date(*date)

    @pytest.mark.parametrize("printed", ["31/02/2026", "05/12/2026 y 06/12/2026", "MERCADO SOL", "", None])
    def test_impossible_conflicting_or_missing_dates_are_pending(self, printed):
        assert PrintedDateReader().read(printed, "EUR") is None

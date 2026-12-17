from __future__ import annotations

import datetime as dt
import re


class PrintedDateReader:
    """A date exactly as printed → a date, or None (`pending`, FR-EXT-4).

    Numeric dates (DL-56): ISO `2026-12-05` first; otherwise a part over 12 settles the order, and an
    ambiguous one is day first unless the home currency is USD (month first). Two-digit years are
    20xx. Month names in English, Spanish and French (`5 dic 2026`, `Dec 5, 2026`). A time glued to
    the year (`16/10/2618:46`) is ignored. Different dates in the same text → None.
    """

    MONTH_FIRST_CURRENCIES = frozenset({"USD"})

    _ISO = re.compile(r"(?<!\d)((?:19|20)\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
    _NUMERIC = re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.]((?:19|20)\d{2}|\d{2})(?!\d{0,1}[-/.]\d)")
    _MONTHS = {
        **dict.fromkeys(["jan", "january", "ene", "enero", "janv", "janvier"], 1),
        **dict.fromkeys(["feb", "february", "febrero", "fév", "fev", "févr", "fevr", "février", "fevrier"], 2),
        **dict.fromkeys(["mar", "march", "marzo", "mars"], 3),
        **dict.fromkeys(["apr", "april", "abr", "abril", "avr", "avril"], 4),
        **dict.fromkeys(["may", "mayo", "mai"], 5),
        **dict.fromkeys(["jun", "june", "junio", "juin"], 6),
        **dict.fromkeys(["jul", "july", "julio", "juil", "juillet"], 7),
        **dict.fromkeys(["aug", "august", "ago", "agosto", "août", "aout"], 8),
        **dict.fromkeys(["sep", "sept", "september", "septiembre", "septembre", "set", "setiembre"], 9),
        **dict.fromkeys(["oct", "october", "octubre", "octobre"], 10),
        **dict.fromkeys(["nov", "november", "noviembre", "novembre"], 11),
        **dict.fromkeys(["dec", "december", "dic", "diciembre", "déc", "décembre", "decembre"], 12),
    }
    _NAME = r"([a-zA-ZéûÉÛ]{3,10})\.?"
    _DAY_NAME_YEAR = re.compile(r"(?<!\d)(\d{1,2})(?:\s*de)?\s+" + _NAME + r"(?:\s*de)?,?\s+((?:19|20)\d{2}|\d{2})(?!\d)", re.I)
    _NAME_DAY_YEAR = re.compile(_NAME + r"\s+(\d{1,2}),?\s+((?:19|20)\d{2})(?!\d)", re.I)

    def read(self, text: str | None, home_currency: str) -> dt.date | None:
        if not text:
            return None
        found: set[dt.date] = set()
        for match in self._ISO.finditer(text):
            self._add(found, int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if not found:
            for match in self._NUMERIC.finditer(text):
                first, second, year = int(match.group(1)), int(match.group(2)), self._year(match.group(3))
                if first > 12 or second > 12:
                    day, month = (first, second) if first > 12 else (second, first)
                elif home_currency.upper() in self.MONTH_FIRST_CURRENCIES:
                    month, day = first, second
                else:
                    day, month = first, second
                self._add(found, year, month, day)
            for match in self._DAY_NAME_YEAR.finditer(text):
                named_month = self._MONTHS.get(match.group(2).lower())
                if named_month:
                    self._add(found, self._year(match.group(3)), named_month, int(match.group(1)))
            for match in self._NAME_DAY_YEAR.finditer(text):
                named_month = self._MONTHS.get(match.group(1).lower())
                if named_month:
                    self._add(found, int(match.group(3)), named_month, int(match.group(2)))
        if len(found) != 1 or dt.date.min in found:
            return None
        return found.pop()

    @staticmethod
    def _year(text: str) -> int:
        return 2000 + int(text) if len(text) == 2 else int(text)

    @staticmethod
    def _add(found: set[dt.date], year: int, month: int, day: int) -> None:
        try:
            found.add(dt.date(year, month, day))
        except ValueError:
            found.add(dt.date.min)   # an impossible date makes the whole reading uncertain

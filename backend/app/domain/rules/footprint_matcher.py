from __future__ import annotations


class FootprintMatcher:
    """Whether two documents from one merchant look like the same receipt (DL-160, DL-170): their product lines.

    Alike when the line counts differ by at most `MAX_COUNT_GAP` and at least half of the shorter list's names
    appear in the other. Two documents with no product lines are alike. Names arrive normalized.
    """

    MAX_COUNT_GAP = 1

    def alike(self, a: tuple[str, ...], b: tuple[str, ...]) -> bool:
        if abs(len(a) - len(b)) > self.MAX_COUNT_GAP:
            return False
        shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
        if not shorter:
            return not longer
        shared = sum(1 for name in shorter if name in set(longer))
        return 2 * shared >= len(shorter)

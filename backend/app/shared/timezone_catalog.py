from __future__ import annotations

import zoneinfo


class TimezoneCatalog:
    """IANA time zone names known to this system (DL-26). Pure lookup, no I/O beyond the tz database."""

    def is_known(self, name: str) -> bool:
        if not name or name != name.strip():
            return False
        try:
            zoneinfo.ZoneInfo(name)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            return False
        return True

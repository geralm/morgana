from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.domain.models.enums import Mode, PersistenceKind, StorageKind


@dataclass(frozen=True, kw_only=True)
class Settings:
    """Single-row instance and product settings (data-schema.md §3 `settings`, §4.1)."""

    home_currency: str | None = None            # set at setup in Epic 2 (DL-12)
    default_account_id: str | None = None       # "Main" after first start
    mode: Mode = Mode.PILOT                     # FR-SET-1
    persistence: PersistenceKind = PersistenceKind.CSV
    storage: StorageKind = StorageKind.LOCAL
    capabilities_json: dict[str, Any] = field(default_factory=dict)
    ocr_languages: str = "spa,eng"
    debug_tracing_until: datetime | None = None
    last_review_reminder_at: datetime | None = None
    timezone: str | None = None                 # IANA name from the browser at setup; None = UTC (DL-26, DL-38)
    language: str = "en"                        # card text language, `en` or `es` (DL-48)

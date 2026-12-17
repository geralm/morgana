"""What a photo file says about itself, beside what it shows (DL-161)."""
from __future__ import annotations

import datetime as dt
from typing import Protocol

from app.shared.result import ErrorDetail, Result


class IPhotoCaptureDate(Protocol):
    def read(self, data: bytes) -> Result[dt.date | None, ErrorDetail]:
        """The day the photo was taken, when the file records it; None when it does not or cannot be read."""
        ...

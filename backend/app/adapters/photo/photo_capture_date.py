from __future__ import annotations

import datetime as dt
import io

from PIL import Image

from app.shared.result import ErrorDetail, Result


class PhotoCaptureDate:
    """`IPhotoCaptureDate` from EXIF (DL-161): when the photo was taken, else when the file was last written by
    the camera. A format Pillow cannot open (HEIC) or a file without EXIF gives no date."""

    _EXIF_IFD = 0x8769
    _TAKEN = 0x9003       # DateTimeOriginal
    _WRITTEN = 0x0132     # DateTime

    def read(self, data: bytes) -> Result[dt.date | None, ErrorDetail]:
        try:
            with Image.open(io.BytesIO(data)) as image:
                exif = image.getexif()
                stamp = exif.get_ifd(self._EXIF_IFD).get(self._TAKEN) or exif.get(self._WRITTEN)
        except Exception:   # an unreadable image has no date; the photo itself is read elsewhere
            return Result.ok(None)
        return Result.ok(self._day(stamp))

    @staticmethod
    def _day(stamp: object) -> dt.date | None:
        """EXIF writes `YYYY:MM:DD HH:MM:SS`; blanks or zeros mean unknown."""
        if not isinstance(stamp, str):
            return None
        try:
            return dt.datetime.strptime(stamp.strip()[:10], "%Y:%m:%d").date()
        except ValueError:
            return None

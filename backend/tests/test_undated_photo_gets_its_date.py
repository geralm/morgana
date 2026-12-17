"""DL-161: a photo with no printed date takes the day it was taken, when the file records it (a value read,
FR-EXT-4). Otherwise its date stays `pending` and the date card offers the day it was sent, pre-filled; one tap
confirms it as the owner's value. A printed date that cannot be read is not replaced by either."""
from __future__ import annotations

import dataclasses
import datetime as dt
import io

from PIL import Image

from app.adapters.photo.photo_capture_date import PhotoCaptureDate
from app.application.ingestion.extraction_checker import CheckContext, ExtractionChecker
from app.application.ingestion.extraction_result import ExtractedItem, ExtractionResult, Read
from app.application.operations.commands.movements import RegisterMovementsCommand
from app.application.operations.commands.review import ResolveReviewCommand
from app.domain.models.enums import EvidenceKind, ReviewKind, ValueStatus
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.currency_detector import CurrencyDetector
from app.domain.rules.number_text import NumberText
from app.domain.rules.printed_date_reader import PrintedDateReader
from tests.conftest import TODAY, Harness

CHECKER = ExtractionChecker(CardNumberMasker(), NumberText(), PrintedDateReader(), CurrencyDetector({"EUR"}))
TAKEN = dt.date(2026, 11, 28)


def _jpeg(exif_date: str | None) -> bytes:
    image, exif = Image.new("RGB", (8, 8)), Image.Exif()
    if exif_date:
        exif.get_ifd(0x8769)[0x9003] = exif_date   # DateTimeOriginal
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()


def _photo(date: Read, taken: dt.date | None, document: str = "doc-1"):
    receipt = ExtractionResult(document_type="receipt", merchant=Read(value="MERCADO SOL"), date=date,
                               total=Read(value="4,19"),
                               items=[ExtractedItem(original_text=Read(value="NARANJAS"), line_total=Read(value="4,19"))])
    return CHECKER.check(receipt, CheckContext(document, EvidenceKind.PHOTO, "EUR", 2, [], taken))


def test_the_capture_date_is_read_from_the_file() -> None:
    reader = PhotoCaptureDate()
    assert reader.read(_jpeg("2026:11:28 19:42:05")).value == TAKEN
    assert reader.read(_jpeg(None)).value is None
    assert reader.read(_jpeg("0000:00:00 00:00:00")).value is None
    assert reader.read(b"not an image").value is None


def test_an_undated_photo_takes_its_capture_date() -> None:
    movement = _photo(Read(), TAKEN).movement
    assert (movement.date, movement.date_status) == (TAKEN, ValueStatus.CONFIRMED)
    assert [(e.field, e.source_text) for e in movement.evidence if e.field == "date"] == [("date", "2026-11-28")]


def test_a_printed_date_that_cannot_be_read_stays_pending() -> None:
    checked = _photo(Read(value="3?/1?/2026"), TAKEN)
    assert (checked.movement.date, checked.movement.date_status) == (None, ValueStatus.PENDING)


def test_without_one_the_sent_day_is_offered_and_one_tap_confirms_it(harness: Harness) -> None:
    movement = _photo(Read(), None, harness.seed_document("photo")).movement
    assert (movement.date, movement.date_status) == (None, ValueStatus.PENDING)
    movement = dataclasses.replace(movement, account_id=None)
    assert harness.execute(RegisterMovementsCommand(movements=[movement]), harness.OWNER).is_success

    [stored] = harness.rows("movements")
    assert (stored.date, stored.date_status) == (None, ValueStatus.PENDING)   # until the owner says
    [card] = [r for r in harness.rows("review_items") if r.kind is ReviewKind.PENDING_FIELD]
    offer = next(c for c in card.candidates_json if c["id"] == "use_sent_day")
    assert offer["date"] == TODAY.isoformat()                                 # the day the photo arrived

    assert harness.execute(ResolveReviewCommand(review_item_id=card.id, card_version=card.card_version,
                                                option_id="use_sent_day"), harness.OWNER).is_success
    stored = harness.get("movements", stored.id)
    assert (stored.date, stored.date_status) == (TODAY, ValueStatus.USER_PROVIDED)

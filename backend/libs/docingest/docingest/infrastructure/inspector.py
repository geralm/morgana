"""PDF pre-analysis. The ONLY module that reads LiteParse complexity stats.

Uses typed fields only, never LiteParse's `reasons` strings, so a LiteParse
upgrade that adds reasons cannot change routing.
"""
from liteparse import LiteParse, PageComplexityStats

from docingest.domain.models.pages import PageProfile

MIN_NATIVE_TEXT = 50  # chars; below this a page with images is treated as a scan


def inspect_pdf(file_path: str) -> list[PageProfile]:
    stats = LiteParse(quiet=True, ocr_enabled=False).is_complex(file_path)
    return [to_profile(s) for s in stats]


def to_profile(s: PageComplexityStats) -> PageProfile:
    has_images = s.full_page_image or s.image_block_count > 0
    vector_text = bool(s.uncovered_vector_area)
    short_text = s.text_length < MIN_NATIVE_TEXT
    layout = s.layout
    return PageProfile(
        page=s.page_number,
        is_blank=s.text_length == 0 and not has_images and not vector_text,
        # Outlines or images only mean "OCR" when the text layer is short: a text-rich
        # page with vector drawings (code boxes, diagrams) is digital.
        needs_ocr=(s.full_page_image or s.is_garbled
                   or (short_text and (has_images or vector_text))),
        has_images=has_images,
        has_tables=bool(layout and (layout.ruled_table_count or layout.text_table_run_count)),
        complex_layout=bool(layout and layout.is_complex),
    )

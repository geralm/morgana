"""Internal pipeline types. Tool-agnostic: no LiteParse or Docling vocabulary here."""
from dataclasses import dataclass
from enum import Enum

PageRange = tuple[int, int]  # (first, last), 1-based, inclusive


class Extractor(str, Enum):
    DOCLING = "docling"
    LITEPARSE = "liteparse"


@dataclass(slots=True, frozen=True)
class PageProfile:
    """What the pre-analysis knows about a page before extraction."""
    page: int
    is_blank: bool        # nothing to extract
    needs_ocr: bool       # text must come from images/outlines, not the text layer
    has_images: bool
    has_tables: bool      # tables expected (validation: no_tables warning)
    complex_layout: bool  # columns, tables, dense graphics


# Neutral page warning codes. Any loader may emit them.
EMPTY = "empty"                    # page produced no content
LOW_CONFIDENCE = "low_confidence"  # OCR confidence under threshold
PAGE_ERROR = "page_error"          # the tool failed on this page
LAYOUT_COMPLEX = "layout_complex"  # the tool found structure it is not good at
NO_TABLES = "no_tables"            # tables expected but none extracted

# Codes that make the ingester redo a LiteParse document with Docling.
RETRY_ON = frozenset({EMPTY, LOW_CONFIDENCE, PAGE_ERROR, LAYOUT_COMPLEX})

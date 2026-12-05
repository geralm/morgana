"""Per-document routing. Pure functions: no parser is needed to test them.

Measured on the corpus: Docling reads scans, images and tables better, and is
fastest in one call for the whole document. LiteParse is 3-6x faster with the
same text on plain digital documents.
"""
from docingest.domain.models.pages import Extractor, PageProfile


def needs_docling(profile: PageProfile) -> bool:
    """A page LiteParse cannot handle well: scans, images, tables, columns."""
    return profile.needs_ocr or profile.has_images or profile.complex_layout


def choose(profiles: list[PageProfile], available: list[Extractor]) -> Extractor:
    """One extractor for the whole document."""
    if any(needs_docling(p) for p in profiles):
        preferred = Extractor.DOCLING
    else:
        preferred = Extractor.LITEPARSE  # plain digital text
    return preferred if preferred in available else available[0]


def upgrade_for(extractor: Extractor, available: list[Extractor]) -> Extractor | None:
    """The extractor that redoes a document LiteParse struggled with, if configured."""
    if extractor == Extractor.LITEPARSE and Extractor.DOCLING in available:
        return Extractor.DOCLING
    return None

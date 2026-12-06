"""An image file read as a document: one image, no text."""
import asyncio
from io import BytesIO

from PIL import Image

from docingest.domain.models.artifacts import ImageArtifact, IngestedDocument, ReportArtifact


class ImageFileReader:
    """For callers that interpret images themselves (e.g. with a vision model).

    #NOTE: the Ingester would OCR the picture into text instead; this keeps the image.
    """

    async def extract_all(self, file_path: str) -> IngestedDocument:
        image = ImageArtifact(
            page=None,  # an image file has no pages
            image_bytes=await asyncio.to_thread(_to_png, file_path),
            mime_type="image/png",  # the bytes are re-encoded as PNG
        )
        report = ReportArtifact(page=None, file=file_path, status="ok", total_pages=0, pages=[])
        return IngestedDocument(texts=[], tables=[], images=[image], report=report, artifacts=[image])


def _to_png(file_path: str) -> bytes:
    buffer = BytesIO()
    with Image.open(file_path) as image:
        image.save(buffer, format="PNG")
    return buffer.getvalue()

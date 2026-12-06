from __future__ import annotations

from dataclasses import dataclass

from app.shared.result import ErrorDetail, ErrorType, Result


@dataclass(frozen=True)
class IncomingFile:
    """A file sent with a message. `mime_type` comes from its bytes, never from the browser."""

    document_id: str
    filename: str
    mime_type: str
    data: bytes


class UploadPolicy:
    """What a message may carry (DL-57, DL-97, FR-CAP-1): up to 10 files of up to 20 MB: JPEG, PNG, WebP, PDF,
    or a voice note in WebM, Ogg, MP4/M4A, MP3 or WAV.

    The type is read from the file's first bytes; a file that is none of these is refused.
    """

    MAX_FILES = 10
    MAX_BYTES = 20 * 1024 * 1024
    MAX_NAME = 200

    def sniff(self, head: bytes) -> str | None:
        if head.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return "image/webp"
        if head.startswith(b"%PDF-"):
            return "application/pdf"
        if head.startswith(b"\x1a\x45\xdf\xa3"):                        # Matroska/WebM: browser recordings
            return "audio/webm"
        if head.startswith(b"OggS"):
            return "audio/ogg"
        if head[4:8] == b"ftyp":                                          # MP4/M4A: Safari recordings, phones
            return "audio/mp4"
        if head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
            return "audio/mpeg"
        if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            return "audio/wav"
        return None

    @staticmethod
    def is_audio(mime_type: str) -> bool:
        return mime_type.startswith("audio/")

    def check_count(self, count: int) -> Result[None, ErrorDetail]:
        if count > self.MAX_FILES:
            return self._invalid(f"Send at most {self.MAX_FILES} files per message.")
        return Result.ok(None)

    def check_file(self, filename: str, data: bytes) -> Result[str, ErrorDetail]:
        """The file's MIME type, or why it is refused."""
        if len(data) > self.MAX_BYTES:
            return self._invalid(f"“{filename[:self.MAX_NAME]}” is larger than 20 MB.")
        if not data:
            return self._invalid(f"“{filename[:self.MAX_NAME]}” is empty.")
        mime = self.sniff(data[:16])
        if mime is None:
            return self._invalid(f"“{filename[:self.MAX_NAME]}” is not a photo (JPEG, PNG, WebP), a PDF or a voice note "
                                f"(WebM, Ogg, M4A, MP3, WAV).")
        return Result.ok(mime)

    @staticmethod
    def _invalid(message: str) -> Result[str, ErrorDetail]:
        return Result.fail(ErrorType.VALIDATION_ERROR, ErrorDetail("invalid_file", message, {"fields": ["files"]}))

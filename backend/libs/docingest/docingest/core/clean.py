"""Deterministic, conservative text normalisation. Never rewrites digits, dates or currency."""
import re
import unicodedata

from docingest.domain.models.artifacts import ExtractionArtifact, TableArtifact, TextArtifact

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‍⁠﻿]")
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_SPACES = re.compile(r"[ \t]+")
_BLANK_LINES = re.compile(r"\n{3,}")
_IMAGE_PLACEHOLDER = re.compile(r"<!--\s*image\s*-->")


def clean_text(text: str, keep_layout: bool = False) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _CONTROL.sub("", text)
    text = _IMAGE_PLACEHOLDER.sub("", text)
    if not keep_layout:  # code keeps its whitespace
        text = _HYPHEN_BREAK.sub(r"\1\2", text)
        text = _SPACES.sub(" ", text)
        text = _BLANK_LINES.sub("\n\n", text)
    return text.strip()


def clean(artifacts: list[ExtractionArtifact]) -> list[ExtractionArtifact]:
    """Clean text and table cells; drop empty texts and consecutive duplicate paragraphs."""
    result: list[ExtractionArtifact] = []
    previous_text = None
    for artifact in artifacts:
        if isinstance(artifact, TextArtifact):
            artifact.text = clean_text(artifact.text, keep_layout=artifact.kind == "code")
            if not artifact.text or artifact.text == previous_text:
                continue
            previous_text = artifact.text
        elif isinstance(artifact, TableArtifact):
            artifact.rows = [[clean_text(cell) for cell in row] for row in artifact.rows]
        result.append(artifact)
    return result

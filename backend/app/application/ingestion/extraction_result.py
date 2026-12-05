"""The extraction schema (agents.md §2 "Extraction schema"): values exactly as printed, never computed."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Read(BaseModel):
    value: str | None = Field(default=None, description="Exactly as printed; null if it cannot be read with certainty.")
    source_text: str | None = Field(default=None, description="The printed line the value comes from.")


class ExtractedItem(BaseModel):
    original_text: Read = Field(default_factory=Read)
    quantity: Read = Field(default_factory=Read)
    unit_price: Read = Field(default_factory=Read)
    line_total: Read = Field(default_factory=Read)
    discount: Read = Field(default_factory=Read, description="Only if printed for this line unambiguously.")
    package_size: Read = Field(default_factory=Read, description="Only if printed, e.g. '200G', '1L'.")


class ExtractionResult(BaseModel):
    """One receipt or invoice. A PDF may hold several (`ExtractionBatch`)."""

    document_type: Literal["receipt", "invoice", "statement", "non_financial", "unknown"]
    currency_printed: Read = Field(default_factory=Read)
    merchant: Read = Field(default_factory=Read)
    date: Read = Field(default_factory=Read)
    total: Read = Field(default_factory=Read)
    payment_method: Read = Field(default_factory=Read)
    card_last4: Read = Field(default_factory=Read)
    items: list[ExtractedItem] = Field(default_factory=list)
    receipt_discounts: list[Read] = Field(default_factory=list)
    page: int | None = Field(default=None, description="First page of this receipt in a multi-page document.")


class ExtractionBatch(BaseModel):
    """Every receipt or invoice found in one document (agents.md §2: a PDF may contain several)."""

    results: list[ExtractionResult] = Field(default_factory=list)

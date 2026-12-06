from __future__ import annotations


class PendingFields:
    """FR-EXT-4: which status says whether a printed field could be read. Evidence names fields as printed ("total",
    "line_total"); the record keeps each value's status under its own name ("amount_status")."""

    MOVEMENT = {"total": "amount_status", "date": "date_status", "merchant": "merchant_status"}
    ITEM = {"line_total": "line_total_status", "unit_price": "unit_price_status", "quantity": "quantity_status"}

    def status_field(self, field: str, on_item: bool) -> str | None:
        return (self.ITEM if on_item else self.MOVEMENT).get(field)

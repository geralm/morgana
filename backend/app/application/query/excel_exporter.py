from __future__ import annotations

import datetime as dt
import functools
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.application.query.analysis_dataset import AnalysisDataset, Dataset
from app.application.query.analysis_filters import AnalysisFilters
from app.domain.models.movement import Item, Movement
from app.ports.export import ISpreadsheetWriter, Sheet
from app.ports.persistence import IUnitOfWorkFactory
from app.ports.storage import IStorageProvider
from app.shared.clock import Clock
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.id_generator import IdGenerator
from app.shared.result import ErrorDetail, ErrorType, Result
from app.shared.text_normalizer import TextNormalizer

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass(frozen=True)
class ExportRef:
    export_id: str
    filename: str
    movements: int
    products: int
    with_pending: int     # records with an unread value (FR-ANA-5)
    data_version: int


class ExportLabels:
    """Sheet and column names in the owner's language (DL-48)."""

    _TEXT = {
        "en": {
            "movements": "Movements", "products": "Products", "notes": "Notes",
            "movement_cols": ["Date", "Type", "Merchant", "Amount", "Amount status", "Currency", "Category", "Tags",
                              "Account", "Note", "Decided by", "Products", "Movement id"],
            "product_cols": ["Date", "Merchant", "Product as printed", "Quantity", "Quantity status", "Unit price",
                             "Line total", "Line total status", "Discount", "Package size", "Package unit",
                             "Category", "Tags", "Movement id"],
            "notes_cols": ["Item", "Value"], "generated": "Generated", "data_version": "Data version",
            "period": "Period", "all": "all", "filters": "Filters", "none": "none",
            "count_movements": "Movements", "count_products": "Products",
            "pending": "Records with an unread value (left empty, status shown)",
            "rule": "Values as recorded; no totals or formulas. Figures in the app come from the same records.",
        },
        "es": {
            "movements": "Movimientos", "products": "Productos", "notes": "Notas",
            "movement_cols": ["Fecha", "Tipo", "Comercio", "Importe", "Estado del importe", "Moneda", "Categoría",
                              "Etiquetas", "Cuenta", "Nota", "Decidido por", "Productos", "Id del movimiento"],
            "product_cols": ["Fecha", "Comercio", "Producto tal como se imprimió", "Cantidad", "Estado de la cantidad",
                             "Precio unitario", "Total de la línea", "Estado del total", "Descuento",
                             "Tamaño del envase", "Unidad del envase", "Categoría", "Etiquetas", "Id del movimiento"],
            "notes_cols": ["Concepto", "Valor"], "generated": "Generado", "data_version": "Versión de los datos",
            "period": "Periodo", "all": "todo", "filters": "Filtros", "none": "ninguno",
            "count_movements": "Movimientos", "count_products": "Productos",
            "pending": "Registros con un valor sin leer (vacío, con su estado)",
            "rule": "Valores tal como están registrados; sin totales ni fórmulas. Las cifras de la app salen de los mismos registros.",
            "values": {"expense": "gasto", "income": "ingreso", "transfer": "transferencia", "refund": "devolución",
                       "reimbursement": "reembolso", "confirmed": "confirmado", "user_provided": "indicado por ti",
                       "pending": "sin leer", "user": "tú", "agent": "asistente", "rule": "regla"},
        },
    }

    def of(self, language: str) -> dict[str, Any]:
        return self._TEXT.get(language, self._TEXT["en"])

    def value(self, language: str, raw: str | None) -> str | None:
        """Types, statuses and deciders in the owner's language; English keeps the stored words."""
        return None if raw is None else self.of(language).get("values", {}).get(raw, raw)


class ExcelExporter:
    """The Excel export (FR-ANA-1, DL-89): every active record in the filter, through the same dataset and
    filters as the query engine (FR-ANA-9). Unread values stay empty with their status; no formulas, no totals.
    Stored encrypted under `exports/{id}.xlsx` (ports.md)."""

    _ID = re.compile(r"^[0-9a-f-]{36}$")

    def __init__(self, units: IUnitOfWorkFactory, normalizer: TextNormalizer, writer: ISpreadsheetWriter,
                 storage: IStorageProvider, currencies: CurrencyCatalog, ids: IdGenerator, clock: Clock) -> None:
        self._units = units
        self._dataset = AnalysisDataset(units, normalizer)
        self._writer = writer
        self._storage = storage
        self._currencies = currencies
        self._ids = ids
        self._clock = clock
        self._labels = ExportLabels()

    async def export(self, date_from: dt.date | None = None, date_to: dt.date | None = None,
                     filters: AnalysisFilters = AnalysisFilters()) -> Result[ExportRef, ErrorDetail]:
        async with self._units.read() as uow:
            settings = await uow.settings.get()
        if not settings.is_success:
            return settings.propagate()
        language = settings.value.language if settings.value else "en"
        currency = (settings.value.home_currency if settings.value else None) or "EUR"
        exponent = self._currencies.exponent(currency)
        if not exponent.is_success:
            return exponent.propagate()
        loaded = await self._dataset.load(date_from, date_to, filters, filters.types)
        if not loaded.is_success:
            return loaded.propagate()
        ds = loaded.value
        text = self._labels.of(language)
        categories = self._dataset.expand(ds, filters.category_ids)
        money = "#,##0" + ("." + "0" * exponent.value if exponent.value else "")
        scale = Decimal(10) ** exponent.value
        movement_rows: list[list[Any]] = []
        product_rows: list[list[Any]] = []
        pending = 0
        for m in sorted(ds.movements, key=lambda m: (m.date or dt.date.min, m.id)):
            items = [i for i in ds.items.get(m.id, [])
                     if self._dataset.item_matches(ds, m, i, filters, categories)] if filters.item_level else ds.items.get(m.id, [])
            if filters.item_level and not items and (ds.items.get(m.id)
                                                     or not self._dataset.item_matches(ds, m, None, filters, categories)):
                continue
            movement_rows.append(self._movement(m, ds, currency, scale, language))
            pending += m.amount_minor is None or m.amount_status.value == "pending" or m.date is None
            for item in items:
                product_rows.append(self._product(m, item, ds, scale, language))
                pending += item.line_total_status is not None and item.line_total_status.value == "pending"
        period = f"{date_from or '…'} – {date_to or '…'}" if date_from or date_to else text["all"]
        described = ", ".join(f"{k}={v}" for k, v in filters.extra.items()) or text["none"]
        notes = [[text["generated"], self._clock.now().isoformat(timespec="seconds")],
                 [text["data_version"], ds.data_version], [text["period"], period], [text["filters"], described],
                 [text["count_movements"], len(movement_rows)], [text["count_products"], len(product_rows)],
                 [text["pending"], pending], [text["rule"], ""]]
        sheets = [Sheet(text["movements"], text["movement_cols"], movement_rows, {3: money}),
                  Sheet(text["products"], text["product_cols"], product_rows, {5: money, 6: money, 8: money}),
                  Sheet(text["notes"], text["notes_cols"], notes)]
        data = self._writer.write(sheets)
        if not data.is_success:
            return data.propagate()
        export_id = self._ids.new_id()
        stored = await self._storage.put(self._key(export_id), data.value, _XLSX)
        if not stored.is_success:
            return stored.propagate()
        return Result.ok(ExportRef(export_id, self.filename(export_id), len(movement_rows), len(product_rows),
                                   pending, ds.data_version))

    async def read(self, export_id: str) -> Result[bytes, ErrorDetail]:
        if not self._ID.match(export_id):
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Export not found.", {"id": export_id}))
        found = await self._storage.get(self._key(export_id))
        if not found.is_success:
            return Result.fail(ErrorType.NOT_FOUND, ErrorDetail("not_found", "Export not found.", {"id": export_id}))
        return found

    @staticmethod
    def filename(export_id: str) -> str:
        return f"finance-export-{export_id[:8]}.xlsx"

    @staticmethod
    def _key(export_id: str) -> str:
        return f"exports/{export_id}.xlsx"

    def _movement(self, m: Movement, ds: Dataset, currency: str, scale: Decimal, language: str) -> list[Any]:
        v = functools.partial(self._labels.value, language)
        tags = sorted(ds.categories[t].name for t in ds.movement_tags.get(m.id, set()) if t in ds.categories)
        account = ds.accounts.get(m.account_id or "")
        return [m.date, v(m.type.value), m.merchant, self._amount(m.amount_minor, m.amount_status, scale),
                v(m.amount_status.value), currency, ds.category_path(m.category_id), ", ".join(tags) or None,
                account.name if account else None, m.note, v(m.decided_by.value if m.decided_by else None),
                len(ds.items.get(m.id, [])), m.id]

    def _product(self, m: Movement, item: Item, ds: Dataset, scale: Decimal, language: str) -> list[Any]:
        v = functools.partial(self._labels.value, language)
        tags = sorted(ds.categories[t].name for t in ds.item_tags.get(item.id, set()) if t in ds.categories)
        return [m.date, m.merchant, item.original_text, item.quantity,
                v(item.quantity_status.value if item.quantity_status else None),
                self._amount(item.unit_price_minor, item.unit_price_status, scale),
                self._amount(item.line_total_minor, item.line_total_status, scale),
                v(item.line_total_status.value if item.line_total_status else None),
                None if item.discount_minor is None else Decimal(item.discount_minor) / scale,
                item.package_size_value, item.package_size_unit.value if item.package_size_unit else None,
                ds.category_path(item.category_id), ", ".join(tags) or None, m.id]

    @staticmethod
    def _amount(minor: int | None, status: Any, scale: Decimal) -> Decimal | None:
        """Unread values stay empty (rule 4); the status column says why."""
        if minor is None or (status is not None and status.value == "pending"):
            return None
        return Decimal(minor) / scale

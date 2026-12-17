from __future__ import annotations

from app.adapters.export.openpyxl_writer import OpenpyxlWriter
from app.adapters.sandbox.subprocess.subprocess_sandbox import SubprocessSandbox
from app.application.export.full_export import FullExport
from app.application.query.excel_exporter import ExcelExporter
from app.application.query.history_queries import HistoryQueries
from app.application.query.movement_queries import MovementQueries
from app.application.query.query_engine import QueryEngine
from app.composition.ledger_module import LedgerModule
from app.composition.platform_module import PlatformModule
from app.domain.rules.import_allowlist import ImportAllowlist
from app.ports.sandbox import ISandbox
from app.shared.currency_catalog import CurrencyCatalog


class InsightsModule:
    """Figures and records read back (FR-ANA, FR-DSH): the query engine every figure comes from (rule 2), the
    Python sandbox (rule 12), exports, and the record browsers."""

    def __init__(self, p: PlatformModule, ledger: LedgerModule) -> None:
        self.query_engine = QueryEngine(p.unit_of_work_factory, p.text_normalizer)   # chat and API (FR-ANA-9)
        self.sandbox: ISandbox = SubprocessSandbox(ImportAllowlist())   # AD-14: generated Python only here (rule 12)
        self.excel_exporter = ExcelExporter(p.unit_of_work_factory, p.text_normalizer, OpenpyxlWriter(),
                                            p.storage, CurrencyCatalog(), p.id_generator, p.clock)
        self.movement_queries = MovementQueries(p.unit_of_work_factory)
        self.history_queries = HistoryQueries(p.unit_of_work_factory)
        self.full_export = FullExport(p.unit_of_work_factory, p.storage, p.codec, p.clock)

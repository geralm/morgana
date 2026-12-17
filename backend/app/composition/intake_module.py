from __future__ import annotations

from pathlib import Path

from app.adapters.llm.langchain_embedder import LangChainEmbedder
from app.adapters.parser.docingest.docingest_parser import DocingestParser
from app.adapters.photo.photo_capture_date import PhotoCaptureDate
from app.agents.ingestion.ingestion_graph import IngestionGraph
from app.application.classification.category_suggester import CategorySuggester
from app.application.classification.similar_items import SimilarItems
from app.application.conversation.conversation_directory import ConversationDirectory
from app.application.conversation.conversation_store import ConversationStore
from app.application.conversation.conversation_titler import ConversationTitler
from app.application.conversation.message_service import MessageService
from app.application.ingestion.document_files import DocumentFiles
from app.application.ingestion.extraction_checker import ExtractionChecker
from app.application.ingestion.voice_intake import VoiceIntake
from app.application.settings.ocr_language_source import OcrLanguageSource
from app.application.unprocessed.unprocessed_queries import UnprocessedQueries
from app.composition.ledger_module import LedgerModule
from app.composition.platform_module import PlatformModule
from app.domain.rules.card_number_masker import CardNumberMasker
from app.domain.rules.currency_detector import CurrencyDetector
from app.domain.rules.number_text import NumberText
from app.domain.rules.printed_date_reader import PrintedDateReader
from app.domain.rules.vector_similarity import VectorSimilarity
from app.shared.currency_catalog import CurrencyCatalog

PROMPTS = Path(__file__).resolve().parent.parent / "agents" / "prompts"


class IntakeModule:
    """What the owner sends, turned into records (FR-CAP, FR-EXT): the document reader, extraction, the
    classification suggestions, the conversation and its messages, stored files."""

    def __init__(self, p: PlatformModule, ledger: LedgerModule) -> None:
        currencies = CurrencyCatalog()
        # The document reader (AD-7, DL-54): off when APP_MODELS_DIR is unset (tests, dev CLI).
        self.document_parser = DocingestParser(
            p.config.models_dir, OcrLanguageSource(p.unit_of_work_factory, p.instance_store))
        self.embedder = LangChainEmbedder(p.chat_models, p.usage_recorder)
        self.category_suggester = CategorySuggester(
            p.unit_of_work_factory, ledger.hint_book,
            SimilarItems(ledger.hint_book, self.embedder, ledger.operations, VectorSimilarity()),
            p.agent_llm, p.text_normalizer, (PROMPTS / "classification.md").read_text(encoding="utf-8"))
        self.ingestion = IngestionGraph(
            p.unit_of_work_factory, ledger.operations, p.storage, self.document_parser, p.agent_llm,
            p.vision_llm, ExtractionChecker(CardNumberMasker(), NumberText(), PrintedDateReader(),
                                            CurrencyDetector(currencies.codes())),
            CardNumberMasker(), currencies, p.event_bus, p.clock, self.category_suggester, PhotoCaptureDate())
        self.conversations = ConversationDirectory(p.unit_of_work_factory, p.clock, p.id_generator)   # DL-175
        self.conversation = ConversationStore(p.unit_of_work_factory, CardNumberMasker(), p.clock, self.conversations)
        self.conversation_titler = ConversationTitler(self.conversations, p.agent_llm, p.event_bus, CardNumberMasker(),
                                                      (PROMPTS / "conversation_title.md").read_text(encoding="utf-8"))
        self.messages = MessageService(p.unit_of_work_factory, ledger.operations, self.conversation, p.clock,
                                       p.id_generator)
        self.voice_intake = VoiceIntake(p.unit_of_work_factory, ledger.operations, p.storage, p.transcriber,
                                        CardNumberMasker(), p.event_bus, p.clock)
        self.document_files = DocumentFiles(p.unit_of_work_factory, p.storage)
        self.unprocessed_queries = UnprocessedQueries(p.unit_of_work_factory)

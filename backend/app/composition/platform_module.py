from __future__ import annotations

from pathlib import Path

from app.adapters.events.in_process.in_process_event_bus import InProcessEventBus
from app.adapters.llm.agent_llm_resolver import AgentLLMResolver
from app.adapters.llm.chat_model_factory import ChatModelFactory
from app.adapters.llm.debug_tracer import DebugTracer
from app.adapters.llm.langchain_environment import LangChainEnvironment
from app.adapters.llm.transcriber_resolver import TranscriberResolver
from app.adapters.llm.usage_recorder import UsageRecorder
from app.adapters.llm.vision_llm_resolver import VisionLLMResolver
from app.adapters.persistence.instance_store import InstanceStore
from app.adapters.persistence.row_codec import RowCodec
from app.adapters.persistence.single_process_guard import SingleProcessGuard
from app.adapters.persistence.sqlite.sqlite_database import SqliteDatabase
from app.adapters.persistence.sqlite.sqlite_unit_of_work import SqliteUnitOfWorkFactory
from app.adapters.secrets.file_secret_store import FileSecretStore
from app.adapters.secrets.secret_key_file import SecretKeyFile
from app.adapters.secrets.secret_key_move import SecretKeyMove
from app.adapters.security.argon2_password_hasher import Argon2PasswordHasher
from app.adapters.storage.encrypting.encrypting_storage_provider import EncryptingStorageProvider
from app.adapters.storage.local.local_storage_provider import LocalStorageProvider
from app.application.events.event_log import EventLog
from app.config.bootstrap_config import BootstrapConfig
from app.shared.clock import Clock, SystemClock
from app.shared.currency_catalog import CurrencyCatalog
from app.shared.dataclass_codec import DataclassCodec
from app.shared.id_generator import IdGenerator, UuidIdGenerator
from app.shared.money_parser import MoneyParser
from app.shared.result import ErrorDetail, Result
from app.shared.text_normalizer import TextNormalizer


class PlatformModule:
    """What every context stands on: clock and ids, the store, the key and secrets, stored files, events, and the
    language-model gateway with its usage records (architecture.md §2–§4)."""

    def __init__(self, config: BootstrapConfig, clock: Clock | None, id_generator: IdGenerator | None) -> None:
        self.config = config
        self.clock: Clock = clock or SystemClock()
        self.id_generator: IdGenerator = id_generator or UuidIdGenerator()
        self.text_normalizer = TextNormalizer()
        self.codec = DataclassCodec()
        self.money = MoneyParser(CurrencyCatalog())

        self.single_process_guard = SingleProcessGuard(config.data_dir)
        # No store until setup creates finance.db (DL-37, DL-158).
        self.unit_of_work_factory = SqliteUnitOfWorkFactory(self.codec)
        self.instance_store = InstanceStore(config.data_dir / "finance.db", self.unit_of_work_factory,
                                            self._database)
        self.secret_key_move = SecretKeyMove(config.data_dir / "secret.key", config.keys_dir / "secret.key")
        self.secret_key = SecretKeyFile(config.keys_dir / "secret.key")
        self.secrets = FileSecretStore(config.data_dir / "secrets.enc", self.secret_key)
        self.password_hasher = Argon2PasswordHasher()
        # NFR-6, DL-14: documents and audio are encrypted at rest with the instance key.
        self.storage = EncryptingStorageProvider(LocalStorageProvider(config.files_dir), self.secret_key)
        self.event_bus = InProcessEventBus()
        self.event_log = EventLog(self.event_bus)

        LangChainEnvironment().lock_down()   # no LangSmith tracing, ever (AD-21)
        self.usage_recorder = UsageRecorder(self.unit_of_work_factory, self.clock, self.id_generator)
        self.debug_tracer = DebugTracer(config.data_dir / "traces", self.clock, self.id_generator)
        self.chat_models = ChatModelFactory(self.unit_of_work_factory, self.secrets, self.usage_recorder,
                                            self.debug_tracer)
        self.agent_llm = AgentLLMResolver(self.chat_models)
        self.vision_llm = VisionLLMResolver(self.chat_models)   # photos (AD-20, A24)
        self.transcriber = TranscriberResolver(self.chat_models, self.usage_recorder)   # voice notes (FR-CAP-2)

    def start(self) -> Result[None, ErrorDetail]:
        """Checks that must pass before serving: one worker only, in every mode (AD-13, DL-34);
        the instance key is moved to its own volume (DL-162), then exists or is created (architecture.md §4)."""
        guarded = self.single_process_guard.acquire()
        if not guarded.is_success:
            return guarded.propagate()
        moved = self.secret_key_move.run()   # before the key is first read (DL-162)
        if not moved.is_success:
            return moved.propagate()
        key = self.secret_key.fernet()
        if not key.is_success:
            return key.propagate()
        opened = self.instance_store.open_existing()   # nothing to open before setup (DL-37)
        return opened.propagate() if not opened.is_success else Result.ok(None)

    @staticmethod
    def _database(path: Path) -> SqliteDatabase:
        return SqliteDatabase(path, RowCodec())

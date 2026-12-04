# Ports

Every port is a `typing.Protocol` in `backend/app/ports/`. Ports use only standard-library types, domain types and `shared/` types. Adapters live in `backend/app/adapters/` and are wired by the `Container` in `main.py`.

**Return types:** every port method that can fail returns `Result[T, ErrorDetail]` (conventions.md §2). For readability, the signatures below show only the success type `T`: read `-> Account | None` as `-> Result[Account | None, ErrorDetail]`, and `-> None` as `-> Result[None, ErrorDetail]`. `IEventBus.subscribe` and `IAgentLLM.chat_model` are the exceptions and return their types directly.

## Persistence

```python
class IUnitOfWork(Protocol):
    async def __aenter__(self) -> "IUnitOfWork": ...
    async def __aexit__(self, exc_type, exc, tb) -> None: ...   # rollback on exception
    async def commit(self) -> None: ...                           # also increments meta.data_version
    accounts: IRepository[Account]
    categories: IRepository[Category]
    documents: IRepository[Document]
    evidence: IRepository[Evidence]
    movements: IRepository[Movement]
    items: IRepository[Item]
    receipt_discounts: IRepository[ReceiptDiscount]
    links: IRepository[Link]
    tags: IRepository[Tag]
    equivalences: IRepository[EquivalenceGroup]
    hints: IRepository[Hint]
    review_items: IRepository[ReviewItem]
    unprocessed: IRepository[UnprocessedItem]
    plans: IRepository[Plan]
    audit: IAppendOnlyRepository[AuditEntry]
    operation_groups: IRepository[OperationGroup]
    messages: IRepository[ConversationMessage]
    settings: ISettingsRepository
    meta: IMetaRepository

class IRepository(Protocol[T]):
    async def get(self, id: str) -> T | None: ...
    async def find(self, where: Filter, order_by: list[str] | None = None,
                   limit: int | None = None, offset: int = 0) -> list[T]: ...
    async def add(self, entity: T) -> None: ...
    async def update(self, entity: T) -> None: ...     # caller has already bumped version
    async def remove(self, id: str) -> None: ...      # physical delete: ONLY used by purge

class IAppendOnlyRepository(Protocol[T]):
    async def append(self, entity: T) -> None: ...
    async def find(self, where: Filter, ...) -> list[T]: ...
    async def redact(self, ids: list[str]) -> None: ...  # purge only (INV-8)
```

`Filter` is a small domain value object (field equality, ranges, `in`), translated by each adapter. The query engine may use an adapter-specific fast path (SQL) behind a separate `IAnalyticsReader` port if performance needs it; until then it reads through repositories.

Only the operations layer opens a unit of work for writing. Read-only services (query engine, agents' read tools) use `IReadOnlyUnitOfWork`, which exposes the same repositories without `add`, `update`, `remove` or `commit`.

## Files

```python
class IStorageProvider(Protocol):
    async def put(self, key: str, data: bytes, mime_type: str) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...      # purge only
    async def exists(self, key: str) -> bool: ...
```

Keys: `documents/{yyyy}/{mm}/{document_id}{ext}`, `exports/{id}.xlsx`. Local adapter stores under `/app/files`; MinIO adapter uses one bucket.

## Document reading

```python
@dataclass
class ParsedDocument:
    artifacts: list[ParsedArtifact]   # text and tables in page order (images ignored in MVP)
    status: Literal["ok", "partial", "failed"]
    page_count: int | None
    pages: list[PageStatus]           # page number, status, tool, warnings
    sha256: str
    warnings: list[str]

class IDocumentParser(Protocol):
    async def parse(self, data: bytes, filename: str, pages: tuple[int, int] | None = None) -> ParsedDocument: ...
```

docingest adapter: writes bytes to a temp file, calls `ingester.extract_all`, maps `TextArtifact`/`TableArtifact`/`ReportArtifact` into the dataclasses above. `create_ingester` runs once at startup with `IngestConfig(ocr_language=settings.ocr_languages, models_dir="/opt/models", emit_images=False, max_pages=<setting, default 30>, max_parallel_reads=1)`. A password-protected or unreadable PDF returns `status="failed"` with a warning; the adapter never raises for document problems.

## LLM capabilities

```python
class IAgentLLM(Protocol):
    def chat_model(self) -> "BaseChatModel": ...       # LangChain-compatible model for LangGraph; adapters only
    async def structured(self, system: str, content: list[ContentPart], schema: type[BaseModel]) -> BaseModel: ...

class IVisionLLM(Protocol):
    async def extract(self, image: bytes, mime_type: str, schema: type[BaseModel], instructions: str) -> BaseModel: ...

class ITranscriber(Protocol):
    async def transcribe(self, audio: bytes, mime_type: str, language_hint: str | None) -> Transcript: ...

class IEmbedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...
```

- `chat_model()` is the only place a LangChain type crosses a port; it is consumed only by `agents/`.
- Every adapter records a `usage` row (tokens, estimated cost) and never logs content unless debug tracing is on.
- Adapters: `openai`, `anthropic` (agent, vision), `local` (any OpenAI-compatible endpoint, e.g. Ollama, LM Studio, a local Whisper server). A capability with no configured provider resolves to a `DisabledCapability` that raises `CapabilityUnavailable(capability)`; callers turn it into the user message from FR-ERR / A22.

## Sandbox

```python
@dataclass
class SandboxResult:
    ok: bool
    result: Any | None        # parsed JSON printed by the code
    stdout: str               # truncated to 10 kB
    error: str | None         # e.g. "import_not_allowed: requests", "timeout", "memory"

class ISandbox(Protocol):
    async def run(self, code: str, tables: dict[str, list[dict]], limits: SandboxLimits | None = None) -> SandboxResult: ...
```

## Secrets

```python
class ISecretStore(Protocol):
    async def set(self, name: str, value: str) -> None: ...
    async def get(self, name: str) -> str | None: ...       # backend only
    async def masked(self, name: str) -> str | None: ...   # for the API: "sk-…a1b2"
    async def delete(self, name: str) -> None: ...
```

## Events

```python
class IEventBus(Protocol):
    async def publish(self, event: DomainEvent) -> None: ...
    def subscribe(self) -> AsyncIterator[DomainEvent]: ...
```

In-process implementation (single owner, single worker in CSV mode). The SSE route subscribes per session. Event types are listed in `api.md` §3.

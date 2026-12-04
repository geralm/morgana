# Decisions log

Append a row whenever the owner decides something the spec did not cover, or changes a decision. Newest at the bottom. Entries here win over older text elsewhere in `docs/spec/` (README "Precedence").

| Date | ID | Decision | Affects |
| --- | --- | --- | --- |
| 2026-12-04 | DL-1 | Handoff package created from the requirements doc (sections 1–12) and the architecture decisions AD-1 to AD-21. | all |
| 2026-12-04 | DL-2 | `docs/spec/requirements.md` is the unedited Markdown export of the Claude Doc "AI Finance Assistant: Product Requirements", rev 204. | all |
| 2026-12-04 | DL-3 | Backend dependencies are managed with **uv**: `pyproject.toml` + `uv.lock`. Initial runtime dependencies: `fastapi`, `uvicorn[standard]`, `pydantic`. LangGraph is added in Epic 2. | Phase 1, all |
| 2026-12-04 | DL-4 | The frontend image is a multi-stage build: pnpm/Vite build, then unprivileged nginx (alpine) on 8080 serving the static files and proxying `/api` to `backend:8000` with response buffering off (SSE). Local development uses the Vite dev-server proxy. | Phase 1, AD-1, AD-15 |
| 2026-12-04 | DL-5 | `GET /api/health` is exempt from the session check and from `setup_required`. It returns only `{"status": "ok"}`: no content, no version. | Phase 1, AD-17 |
| 2026-12-04 | DL-6 | VAL-3 thresholds confirmed: a future date, or a date more than 365 days ago. Applies to agent writes only; a date entered by the owner counts as confirmed. The movement is registered with its date, and a `date_check` review item is opened. | Epic 1, VAL-3 |
| 2026-12-04 | DL-7 | VAL-1 applies only when an amount is present. An empty amount with status `pending` is valid (FR-EXT-4). | Epic 1, VAL-1 |
| 2026-12-04 | DL-8 | VAL-2 confirmation: commands carry a `confirmed_over_limit` flag that only user actors can set. Without it, a refund or reimbursement above its expense is rejected with `VAL-2`. An agent write over the limit becomes a `proposed_change` review item in every mode. | Epic 1, Epic 5, VAL-2 |
| 2026-12-04 | DL-9 | Agent writes are validated (VAL-1–7) **before** Pilot converts them into a `proposed_change`, and validated again when the owner approves. Invalid agent writes are rejected immediately with the rule ID. | Epic 1, operations.md §1–2 |
| 2026-12-04 | DL-10 | System records (documents, review items, unprocessed items) are audited with `actor=system`. Every commit increments `meta.data_version`. | Epic 1, FR-EDT-3, NFR-5 |
| 2026-12-04 | DL-11 | `undo_group` without conflicts follows the normal mode rules. If it would overwrite later changes: an agent's undo becomes a `proposed_change` in every mode; an owner's undo requires a preview first (`undo_group` gains `preview`, like `revert_record`). | Epic 1, FR-EDT-4, operations.md §6 |
| 2026-12-04 | DL-12 | Minor units follow each currency's ISO 4217 exponent, from a `CurrencyCatalog` class in `shared/` (no dependency). `settings.home_currency` is seeded empty in Epic 1 and set at setup in Epic 2. The Epic 1 bootstrap persistence default is `csv`. | Epic 1, Epic 2, FR-SET-1 |
| 2026-12-04 | DL-13 | Items and movements can both carry tags. The unit of work exposes two repositories, `item_tags` and `movement_tags`, matching the `item_tag` and `movement_tag` tables (replaces the single `tags` repository in ports.md). | Epic 1, data-schema.md, ports.md |
| 2026-12-04 | DL-14 | NFR-6 (documents and audio encrypted at rest) is met by an `EncryptingStorageProvider` decorator added in Epic 2, using the same key material as `ISecretStore`. Local storage in Epic 1 is unencrypted and holds only developer test files. | Epic 1, Epic 2, NFR-6 |
| 2026-12-04 | DL-15 | The developer CLI lives in `backend/app/devtools/` (`__main__.py` + `DevCli` class), gets its services from `Container`, and is imported by nothing. | Epic 1 |
| 2026-12-04 | DL-16 | MinIO credentials come from an optional, gitignored `minio.env` file (`env_file: {path: minio.env, required: false}`), documented in the root README. | Phase 1, AD-5 |
| 2026-12-04 | DL-17 | `GET /api/health` has no service class: `HealthController` builds `Result.ok` itself. A readiness check (store reachable) may add a `HealthService` from Epic 1 on. | Phase 1 |
| 2026-12-04 | DL-18 | nginx keeps its default 1 MB request body limit until Epic 4 raises it for uploads. | Phase 1, Epic 4 |
| 2026-12-04 | DL-19 | The `minio` Compose profile is dropped from the MVP until the owner chooses an image: official MinIO images are no longer publicly pullable. Local storage is the only storage adapter until then. | Phase 1, AD-5 |
| 2026-12-04 | DL-20 | FR-EDT-6 summary: *total amount* = sum of `amount_minor` of affected movements whose amount status is `confirmed` or `user_provided` (pending amounts counted separately); *user-reviewed* = affected movements with `decided_by=user` or a type or amount status of `user_provided`. | Epic 1, FR-EDT-6 |
| 2026-12-04 | DL-21 | Agent edits relay what the owner said: values written by an agent edit get status `user_provided` and source `user_stated`. | Epic 1, FR-EDT-1, FR-EXT-4 |
| 2026-12-04 | DL-22 | A plain `restore` brings back only the record. Undoing the soft-delete group restores its links too (AC-6, FR-EDT-5). | Epic 1, FR-EDT-5 |
| 2026-12-04 | DL-23 | Evidence is optional on a movement (dashboard entries have none). A system `record_document` command arrives in Epic 2; in Epic 1, evidence can only reference documents created by the dev CLI. | Epic 1, Epic 2, NFR-12 |
| 2026-12-04 | DL-24 | In Epic 1 the operations layer publishes `record_changed` and `review_count_changed` only; `card_outdated` detection arrives with cards in Epic 3. | Epic 1, Epic 3 |
| 2026-12-04 | DL-25 | Epic 1 design: `IUnitOfWorkFactory` (`begin()`, `read()`) in `ports/persistence.py`; `DomainEvent` in `domain/models/events.py`, built by `application/events.py`, adapter in `adapters/events/in_process/`; SQLite via stdlib `sqlite3` on one dedicated thread; CSV single-worker guard via `flock` on `/app/data/csv/.lock`; audit entries store full before/after snapshots; first-start seeding through `OperationsService` (actor `system`, `InitializeInstanceCommand`); CSV/SQLite parity checked by `python -m app.devtools parity` with `FixedClock` and `SequentialIdGenerator`. | Epic 1, ports.md, architecture.md |
| 2026-12-04 | DL-26 | Settings gain a `timezone` (IANA name), taken from the browser at setup like the home currency and editable later; `Clock.today()` and business-date rules (VAL-3, "yesterday") use it. Added in Epic 2; until then VAL-3 uses the UTC date. | Epic 2, VAL-3, FR-SET-1 |
| 2026-12-04 | DL-27 | `TriggerType` gains `system` for writes with no message or document behind them (first-start seeding, dev CLI). | Epic 1, data-schema.md `audit_entry` |
| 2026-12-04 | DL-28 | On items, and on a movement's merchant and category, an empty status means "not printed or not given"; `pending` keeps its meaning "printed or required but unreadable" (FR-EXT-2, FR-EXT-4). | Epic 1, data-schema.md |
| 2026-12-04 | DL-29 | `hint.embedding_json` is stored as JSON text, so the record codec can reject floats everywhere else (amounts stay integer minor units). | Epic 1, Epic 6 |
| 2026-12-04 | DL-30 | VAL-2 counts every active link to the expense: the sum of linked refunds and reimbursements cannot exceed the expense amount without the owner's confirmation. | Epic 1, Epic 5, VAL-2 |
| 2026-12-04 | DL-31 | Masking skips an unbroken 13-digit run (EAN-13 product barcode). Grouped 13-digit numbers and 14–19 digit runs are still masked (INV-10). | Epic 1, Epic 4, INV-10 |
| 2026-12-04 | DL-32 | The project stays a simple tool: choose the smallest design that meets the spec. | all |
| 2026-12-04 | DL-33 | Simpler Epic 1 design: one table engine (`TableUnitOfWork`, `TableRepository`, rows in memory per unit of work) over two file formats, `CsvTableStore` and `SqliteTableStore`, so CSV and SQLite behave identically by construction. SQL fast paths, if ever needed, go behind `IAnalyticsReader` (ports.md). Operations layer: `OperationsService` (also publishes events), `ModeAuthorizer`, `AuditedWriter` (also builds the FR-EDT-5/6 impact report), `ReviewItemFactory`, `UndoPlanner` (also rebuilds record history), and one handler per command. | Epic 1, architecture.md §3 |
| 2026-12-04 | DL-34 | One worker in every mode (CSV and SQLite): a `SingleProcessGuard` holds an exclusive lock on `<data dir>/.lock`. A misconfigured second worker is refused (uvicorn restarts and refuses it again) while the first keeps serving; `--workers 1` is fixed in the Dockerfile and README. | Epic 1, AD-13, DL-33 |
| 2026-12-04 | DL-35 | `create_app()` in `backend/app/main.py` is the one allowed module-level function: it is the server entry point uvicorn imports with `--factory`. Everything it builds lives in `Container`. | conventions.md §1, rule 13 |
| 2026-12-04 | DL-36 | Tests approved for Epic 1: mode authorization, undo round trip, validation rules, CSV/SQLite parity, card masking. They live in `backend/tests/`, run with pytest (a dev-only dependency group, not in the image) against temporary folders, with no Docker or network. | Epic 1, AGENTS.md Tests |
| 2026-12-04 | DL-37 | The persistence choice (`csv` or `sqlite`) is made on the setup screen together with the owner password. It is written to `/app/data/instance.json` (not secret) and to settings. No store is opened before setup; seeding (settings, account "Main") runs when setup completes, not at server start. The `APP_PERSISTENCE` environment variable is removed. | Epic 2, architecture.md §3–4, DL-12, DL-27 |
| 2026-12-04 | DL-38 | The setup screen shows home currency and time zone prefilled from the browser (region → currency from a small built-in map; time zone from `Intl`); the owner can change both. If no currency can be guessed, the field is empty and required. | Epic 2, FR-SET-1, DL-26 |
| 2026-12-04 | DL-39 | LLM cost: per capability, the owner may enter prices per million input and output tokens, in the home currency. Empty = tokens only, no cost. The `usage` field is `cost_estimate_micros` (millionths of the currency unit) instead of `cost_estimate_minor`, so small calls do not round to zero. | Epic 2, AD-21, data-schema.md `usage` |
| 2026-12-04 | DL-40 | Proposed values confirmed: session lifetime 90 days, sliding; debug tracing expiry 7 days; login rate limit 5 failed attempts per minute. | Epic 2, architecture.md §5, §7 |
| 2026-12-04 | DL-41 | Owner, session, usage and conversation messages are written by their application services through the unit of work, without audit entries (they are not financial data; auditing messages would copy content). Documents, plans and settings go through the operations layer. API keys go only to `ISecretStore`; settings hold only the secret's name, so no key reaches the audit. | Epic 2, INV-5, AD-10 |
| 2026-12-04 | DL-42 | Until Epic 3, a Pilot proposal is approved from Settings → Debug: the stored command runs through the operations layer as `user_dashboard`, marked as an approved proposal (accounts get `created_by=approved_proposal`; movements keep `decided_by=agent`), and is validated again at approval time. Reject dismisses the item. `card_outdated` arrives in Epic 3. | Epic 2, Epic 3, AD-16 |
| 2026-12-04 | DL-43 | When a transfer needs an account that does not exist ("Took 100 from the ATM" with no Cash), the agent proposes the account in every mode, does not register the transfer, and tells the owner it will register it once the account is approved. | Epic 2, AC-5, FR-MOV-7 |
| 2026-12-04 | DL-44 | The owner password needs at least 8 characters (setup now; password changes later). Files the app creates are readable by the `app` user only (umask 077). | Epic 2, AD-17, architecture.md §4 |
| 2026-12-04 | DL-45 | Saving a capability's provider replaces its whole configuration (provider, model, endpoint, prices); only the API key is kept when left out. | Epic 2, AD-10, DL-39 |
| 2026-12-04 | DL-46 | A movement registered from a chat message that names no date gets the day the message was sent, in the owner's time zone, status `confirmed`, with the message as evidence. Relative words ("yesterday") are resolved against the same day. | Epic 2, FR-CAP-1, FR-EXT-4, DL-26 |
| 2026-12-04 | DL-47 | Tests approved for Epic 2: tool binding by mode, secret masking, auth gate, login rate limit. HTTP tests run the real app from `create_app` through FastAPI's TestClient in temporary folders (`ApiHarness` in `backend/tests/conftest.py`), with no Docker or network. | Epic 2, DL-36, AGENTS.md Tests |

## Proposed values awaiting the owner's confirmation

These were set by the handoff package to make the spec implementable. They are settings with these defaults; confirm or change them before the epic that uses them.

| Item | Proposed default | Where | Epic |
| --- | --- | --- | --- |
| Uncertain match window | Amount within 10% or 2.00 (larger), dates within 3 days | operations.md §4 | 5 |
| Text resend detection | Identical normalized text within 10 minutes | operations.md §4 | 5 |
| Date check thresholds (VAL-3) | Future dates, or older than 365 days → `date_check` review item | operations.md §3 | 1 |
| Session lifetime | 90 days, sliding | architecture.md §5 | 2 |
| Sandbox limits | CPU 10 s, memory 512 MB, wall 20 s; import allowlist as listed | architecture.md §6 | 12 |
| Max PDF pages | 30 | ports.md | 4 |
| Debug tracing expiry | 7 days | architecture.md §7 | 2 |
| Performance targets | NFR-9 to NFR-11 as written | requirements.md §6 | all |

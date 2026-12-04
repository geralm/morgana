# Epic 1 — Core data model and operations layer

**Goal:** a runnable backend skeleton with the full data model, both persistence adapters, and the single write path with audit, soft delete and undo. No UI, no LLM.

**Depends on:** nothing. **Requirements:** §4 (all), FR-EDT-1–6, VAL-1–7, OPS-3, NFR-2–5, AD-2, AD-4, AD-9, AD-13.

**Read first:** architecture.md §1–3, data-schema.md, ports.md (Persistence, Files, Events), operations.md §1–3, §6.

## Build

1. Start from the environment built in Phase 1 of `docs/agent-kickoff-prompt.md` (Compose, Dockerfiles, package tree, `shared/result.py`, health check). Add `TextNormalizer`, `Clock` and `IdGenerator` to `shared/`. Every service, handler and adapter method in this epic returns `Result[T, ErrorDetail]` (conventions.md §2).
2. Domain: all entities and enums from data-schema.md; validation rules VAL-1 to VAL-7 as `MovementValidator` in `domain/rules/`; `CardNumberMasker` in `domain/rules/`.
3. Ports: `IUnitOfWork`, `IRepository`, `IAppendOnlyRepository`, `IReadOnlyUnitOfWork`, `IStorageProvider`, `IEventBus`.
4. Adapters: CSV (lock, temp file + `os.replace`, refuse >1 worker) and SQLite (WAL, transaction per unit of work); local storage; in-process event bus. Adapter chosen by a bootstrap setting for now (moves to instance settings in Epic 2).
5. Operations layer: command envelope and `Context`, authorization table (operations.md §2) including Pilot conversion to `proposed_change` review items and Planning rejection, commands `register_movements` (without matching yet), `link`/`unlink`, `edit_fields`, `set_type`, `soft_delete`/`restore`, `bulk`, `undo_group`, `revert_record` (with preview), `create_account`, `create_category`, `update_settings`; audit entries and operation groups with impact summaries; `data_version`.
6. Seed on first start: settings row, account "Main" as default, mode `pilot`.
7. A developer-only CLI (`python -m app.devtools`) to run commands against the store, so the epic can be exercised without UI.

## Out of scope

Matching (Epic 5), hints (Epic 6), purge (Epic 13), API beyond health, auth.

## Done when

- The same sequence of commands produces identical records in CSV and SQLite modes.
- Each command writes audit entries with actor, mode and trigger; a bulk command writes one group with the FR-EDT-6 summary.
- `undo_group` restores records and links exactly (AC-6); `revert_record` preview returns the result without writing.
- An agent-actor command in Planning mode is rejected; in Pilot it creates a `proposed_change` review item and writes nothing else.
- Validation failures write nothing and return the rule ID.
- No module in `domain/` imports from `application/`, `adapters/`, FastAPI or LangGraph.

## Tests to propose to the owner

Operations-layer authorization by mode; undo round-trip; VAL rules; CSV vs SQLite parity.

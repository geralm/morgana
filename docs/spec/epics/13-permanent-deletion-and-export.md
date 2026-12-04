# Epic 13 — Permanent deletion and full export

**Goal:** the owner can permanently delete a document, a record or everything, and export all data at any time.

**Depends on:** 1. **Requirements:** FR-DEL-1–5, INV-8, NFR-7, OPS-3, AD-21 (traces).

**Read first:** operations.md §7, api.md (Purge, exports), frontend.md §5 (`purge_confirm`).

## Build

1. `prepare_purge` (agent tool and dashboard action) → `purge_confirm` card with a summary; scopes `document_only`, `document_and_records`, `record`, `account`.
2. `POST /purge/{id}/confirm` → `purge` command: storage delete, record deletion, audit redaction, debug-trace deletion, content-free trace entry.
3. Full export: a zip with one CSV per table (excluding secrets and sessions), the original files, and a README describing the columns. Offered before account deletion.
4. Account deletion returns the instance to first-launch setup.

## Done when

- AC-7 (both scenarios) holds.
- After purging a document, its text appears nowhere: records, evidence, messages, audit, traces, storage.
- Undo of a group that touched a purged record fails whole with an explanation (OPS-3).

## Tests to propose

Purge leaves no trace of the content across all tables and storage.

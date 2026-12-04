# Epic 4 — Receipt and invoice extraction

**Goal:** photos and PDFs become movements with items, pending fields and evidence, through the ingestion graph.

**Depends on:** 3. **Requirements:** FR-CAP-1, FR-CAP-3, FR-EXT-1–7, INV-10, VAL-4, NFR-10, NFR-12, AD-7, AD-19, AD-20, A24.

**Read first:** agents.md §1–2 (whole ingestion graph and extraction schema), ports.md (Document reading, LLM), architecture.md §2 (backend image, docingest models), operations.md §3.

## Build

1. Vendor docingest into `backend/libs/docingest`, install it, provision models at image build time, `create_ingester` at startup (fail fast with a clear message if models are missing).
2. `IDocumentParser` docingest adapter; `IVisionLLM` adapters (OpenAI, Anthropic, local).
3. Ingestion graph nodes `store` → `handoff` (agents.md §2) **without** `match` and `classify` logic (pass-through until Epics 5–6) and without `decide` (Epic 9).
4. Masking (INV-10) on every text before storage; card last-4 → proposes the account whose `identifier` matches, else default (FR-EXT-6: printed evidence overrides the default).
5. Deterministic checks: amount and date parsing, VAL-4 items vs total → `total_mismatch` review item, foreign currency → `foreign_currency` review item (FR-EXT-7).
6. Evidence rows per value: document, page, `source_text` (NFR-12).
7. SSE `progress` per stage. Upload endpoint accepts images and PDFs.
8. Setup screen line about which provider receives photos (A24).

## Out of scope

Statements and non-financial handling, unprocessed list (Epic 8); duplicates (Epic 5); classification (Epic 6).

## Done when

- AC-1 holds (all three scenarios), with evidence opening the original file at the right page.
- A PDF invoice of several pages with a table split across pages produces one movement with all items.
- A value the model returned as `null` is stored empty with `pending` status; no LLM output is ever written as a number without parsing.
- With no vision provider configured, a photo is kept and the user sees "Photo reading needs a vision provider" (unprocessed list UI comes in Epic 8; until then the chat message is enough).

## Tests to propose

Masking patterns; extraction-result mapping with nulls; VAL-4 check.

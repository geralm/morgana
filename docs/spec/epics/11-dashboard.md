# Epic 11 — Dashboard

**Goal:** a complete dashboard to explore and edit data, using the same operations, queries and cards as the chat.

**Depends on:** 7. **Requirements:** FR-DSH-1–5, NFR-11, FR-ANA-9.

**Read first:** frontend.md §2–3, §5–6; api.md (Movements, Items, Links, Accounts, Categories, Hints, Equivalences, History, Analysis).

## Build

1. Overview, movements (filters, detail with items, evidence, links, history, undo), categories, trends, review queue, unprocessed list, settings sections for accounts, categories, hints and equivalence groups.
2. Forms that call the REST routes with `actor=user_dashboard`; duplicate detection warnings on add (FR-DSH-2).
3. Live refresh from SSE `record_changed`; open chat cards about edited records become outdated (FR-DSH-5).

## Done when

- AC-11 holds.
- Every figure on the overview equals the chat answer for the same question (FR-ANA-9).
- A category changed in the dashboard updates the hint (FR-DSH-4).

## Tests to propose

None beyond earlier epics unless the owner asks; manual check against AC-11.

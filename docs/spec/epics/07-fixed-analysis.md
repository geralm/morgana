# Epic 7 — Fixed analysis

**Goal:** the owner can ask the questions from the product vision and get correct figures with disclosed pending data, in chat and through the analysis API.

**Depends on:** 5, 6. **Requirements:** FR-ANA-1, FR-ANA-4–9, FR-MOV-4–5, INV-2, INV-3, NFR-4.

**Read first:** operations.md §8, agents.md §3 (read and analyse tools, prompt rules 1, 5, 6), api.md (Analysis, exports).

## Build

1. `QueryEngine` methods: `spending`, `movements`, `compare_periods`, `rank`, `price_history` (all bases), `export` (xlsx, openpyxl), each returning `basis`, `excluded_pending`, `excluded_missing_data`, `data_version`.
2. Agent tools wrapping them; chart data returned as series; the chat renders simple charts (pick the charting library with the owner's approval).
3. `/api/analysis/*` and `/api/exports` endpoints calling the same `QueryEngine` methods.

## Done when

- AC-9 first and third scenarios hold.
- "Which products do I buy most often?", "Compare my supermarket spending over the last six months", "Generate an Excel with all my expenses" work end to end.
- The same question through chat and through the API returns the same number for the same `data_version`.

## Tests to propose

Spending with pending fields, transfers and reimbursements; price history with each basis.

# Epic 5 — Duplicates, matching and links

**Goal:** the same purchase is never counted twice, and refunds and reimbursements reduce spending through explicit links.

**Depends on:** 4. **Requirements:** FR-DUP-1–5, FR-MOV-2–4, INV-3, INV-4, VAL-2.

**Read first:** operations.md §4 (matching rules) and §8 (spending), data-schema.md (`link`, `evidence`, `separate_override`), decisions-log.md (proposed thresholds — confirm with the owner first).

## Build

1. Matching service with the six rules of operations.md §4; called inside `register_movements` and by the ingestion `match` node.
2. `attach_evidence` with field merge (never overwrite `user_provided`).
3. `uncertain_match` review items with candidates and "separate purchase"; `separate_override` handling.
4. `link`/`unlink` tools and the reimbursement/refund flow from text ("a friend paid me 20 for the last dinner") using `find_candidates`.
5. Query engine `spending()` net/gross (first version, used by the agent for confirmation messages).

## Done when

- AC-3 (all four scenarios) and AC-4 (both scenarios) hold in Pilot. Automatic behavior for uncertain cases arrives in Epic 9; until then Automatic also creates review items for uncertain matches.
- Resending a fully processed photo registers nothing and says so.
- A reimbursement larger than its expense requires confirmation (VAL-2).

## Tests to propose

Each matching rule with boundary values; net vs gross spending.

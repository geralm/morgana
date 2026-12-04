# Epic 9 — Automatic Mode

**Goal:** in Automatic Mode the agent decides uncertain matches, references and classifications by itself, marks every decision, and reports them so the owner can review or undo.

**Depends on:** 5, 6. **Requirements:** FR-MOD-1, FR-MOD-5–6, FR-DUP-4, FR-CLS-7, FR-MOV-3, FR-EDT-1, FR-EXT-7 (Automatic), FR-ANA-6.

**Read first:** operations.md §2, §4 step 4, §5; agents.md §2 (`decide` node) and §4 (reports).

## Build

1. `decide` node: structured choice among candidates (never new values); `decided_by=agent`.
2. Direct classification: exact hints (`source=hint`) and agent judgment (`source=agent_judgment`).
3. Foreign currency in Automatic: convert with pending amount, reported.
4. Completion report card listing every agent decision with "Review" and "Undo" (FR-MOD-5).
5. `list_agent_decisions` tool and a filter in movements ("decided by agent") (FR-MOD-6).

## Done when

- AC-2 (both scenarios), AC-3 fourth scenario (Automatic part), AC-4 second scenario (Automatic part), AC-6 first two scenarios hold.
- Unreadable values remain pending in Automatic (FR-EXT-4).
- Account and category creation still go through proposals.

## Tests to propose

The `decide` node can only return candidate ids; pending values never filled in Automatic.

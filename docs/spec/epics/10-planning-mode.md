# Epic 10 — Planning Mode

**Goal:** in Planning Mode the agent reads and analyses but writes nothing; it produces plans that the owner can run in Automatic or Pilot, refine, or answer in words.

**Depends on:** 9. **Requirements:** FR-MOD-1–4, OPS-2, FR-MOD table in §3.7 (Planning is read-only; analysis and exports allowed, §5.3).

**Read first:** operations.md §2 (plan_executor), agents.md §2 (`handoff` in Planning) and §3 (`submit_plan`), api.md (Plans), data-schema.md (`plan`).

## Build

1. `submit_plan`: steps are exact operation commands with `step_id` and `depends_on`, plus a readable summary; stored with `data_version`.
2. Plan card with four choices (FR-MOD-2); free text goes back to the agent, which submits a revised plan (new card version).
3. Plan executor: re-validate each step against current data; invalidated steps → `plan_step_invalidated` review items; dependent steps skipped and listed (OPS-2); execute the rest under the chosen mode; the chosen mode persists (FR-MOD-4).
4. Ingestion in Planning: runs up to `classify`, feeds would-be commands into the plan.

## Done when

- AC-8 (all three scenarios) holds.
- Choosing "Pilot" turns each plan step into an approval item; choosing "Automatic" commits them with a report.

## Tests to propose

Re-validation marks a step invalid when its target changed after the plan.

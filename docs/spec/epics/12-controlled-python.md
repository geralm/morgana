# Epic 12 — Controlled Python

**Goal:** questions the fixed operations cannot answer are answered by generated Python, run safely and labeled as custom calculations.

**Depends on:** 7. **Requirements:** FR-ANA-2–3, NFR-8, AD-14, A21.

**Read first:** architecture.md §2 (backend image users and capabilities) and §6, ports.md (Sandbox), operations.md §8 (`table_for_sandbox`), agents.md §3 (prompt rule 5).

## Build

1. `ISandbox` subprocess adapter: import allowlist check, `sandbox` user, empty environment, rlimits, wall timeout, temp directory cleanup.
2. Compose: `cap_drop: [ALL]`, `cap_add: [SETUID, SETGID]` for the backend.
3. `run_python` tool: the agent asks the query engine for input tables, writes code, runs it, explains method and assumptions; code shown on request.

## Done when

- AC-9 second scenario holds.
- As the `sandbox` user, reading `/app/data/secret.key` or any data file fails; writing outside the temp directory fails; a disallowed import is refused before running.
- A runaway loop is stopped by the limits and reported as an error.

## Tests to propose

The isolation checks above, as a small script the owner can run.

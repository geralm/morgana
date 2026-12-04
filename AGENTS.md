# AGENTS.md

Instructions for any coding agent working in this repository. Read this file fully before every session.

## What we are building

A self-hosted, single-owner personal finance assistant. The owner sends receipts, invoices, PDFs, text and voice notes; the app turns them into reliable financial records and answers questions about them in a chat and a dashboard.

The full product specification is in `docs/spec/`. Start with `docs/spec/README.md`.

## How to work

0. **Follow the gated protocol in `docs/agent-kickoff-prompt.md`.** No code is written until the owner approves a plan, and every epic stops at the checkpoints defined there.
1. **Work one epic at a time**, in the order of `docs/spec/epics/`. Do not start an epic until the ones it depends on are done.
2. **Read the epic brief and every spec file it references** before writing code.
3. **Never invent product behavior.** If the spec does not say what should happen, stop and ask the owner. When the owner answers, add the decision to `docs/spec/decisions-log.md` in the same change.
4. **Requirement IDs are the contract.** Cite them (e.g. `FR-DUP-3`, `INV-5`) in commit messages and in code comments where a rule is enforced.
5. At the end of an epic, list each acceptance criterion from the brief and how you verified it.

## Non-negotiable rules

These hold in every epic. If a task seems to require breaking one, stop and ask.

| # | Rule | Source |
| --- | --- | --- |
| 1 | **One write path.** Every change to financial data goes through the operations layer (`backend/app/application/operations/`). Agents, API routes, the dashboard and the plan executor never call repositories to write. | INV-5, NFR-2 |
| 2 | **Figures come from the query engine.** The LLM never computes totals, averages or counts that are shown to the user. | FR-ANA-4, NFR-4 |
| 3 | **Mode limits are enforced in code.** Tools are bound per mode when the agent graph is built, and the operations layer independently rejects agent writes not allowed in the current mode. | NFR-1, FR-MOD-1 |
| 4 | **Never invent values.** A value that could not be read is stored empty with status `pending`. In every mode. | FR-EXT-4 |
| 5 | **Preserve originals.** Original files and the text as read are never overwritten. Corrections are new values with audit history. | Decision 5, §4.2 |
| 6 | **Every write is audited and undoable**, except permanent deletion, which only the owner can trigger from the UI. | FR-EDT-3, FR-DEL-2 |
| 7 | **Amounts are integers in minor units** (cents). Never floats. | data-schema.md |
| 8 | **Never store full card or account numbers.** Mask to the last 4 digits before anything is stored or logged. | INV-10 |
| 9 | **Domain code imports no framework or adapter.** Domain depends on nothing; application depends on domain and ports; adapters implement ports. | architecture.md |
| 10 | **Logs never contain document content, prompts or financial values** unless debug tracing is switched on by the owner. | AD-21 |
| 11 | **Secrets never reach the browser** and are never written in plain text. | AD-10 |
| 12 | **Generated Python runs only through `ISandbox`.** | AD-14 |
| 13 | **Everything lives in a class with one responsibility,** grouped in the layer that owns it. No free helper functions, no `utils.py` / `helpers.py`. | conventions.md §1 |
| 14 | **Expected failures return `Result[T, ErrorDetail]`** from `backend/app/shared/result.py`; exceptions only for programmer errors; adapters never let infrastructure exceptions cross a port. | conventions.md §2 |

## Tests

- Do **not** create test files unless the owner approves them.
- When a test matters (a rule from the table above, a financial calculation, a matching rule), **propose it**: name it, say what it checks and why, and wait for approval.
- Unit and integration test suites start once the app takes shape (the owner will say when).

## Dependencies

- Backend: Python 3.11+, FastAPI, LangGraph. Frontend: React + TypeScript with **pnpm**.
- Keep dependencies minimal. Ask before adding any dependency that is not named in the spec.
- The document reader is the owner's **docingest** library. Do not reimplement document parsing.

## Commands

Fill these in as Epic 1 and Epic 2 create them.

```
docker compose up --build        # run everything
docker compose run backend ...   # backend one-off commands
```

## Repository layout

See `docs/spec/architecture.md` §1.

# Epic 2 — Chat shell, setup, auth and text capture

**Goal:** the owner can start the app with Docker Compose, complete first-launch setup, log in, and register expenses, income and transfers by typing in the chat.

**Depends on:** 1. **Requirements:** FR-CAP-1 (text), FR-MOV-1–8, FR-SET-1–3, AD-1, AD-6, AD-10, AD-12, AD-15, AD-17, AD-21, A22.

**Read first:** architecture.md §2, §4, §5, §7; ports.md (LLM, Secrets, Events); agents.md §3; api.md (Setup, Auth, Settings, Messages, Events); frontend.md §1–3.

## Build

1. Frontend container (Vite, React, TS, pnpm) with shell, setup, login, chat and settings screens; `/api` proxy; SSE client.
2. Instance setup and settings: owner password hash, capability providers, `ISecretStore` (key file + encrypted secrets, masked in API), persistence choice moved into settings, home currency from browser locale.
3. Sessions: cookie, list, revoke, login rate limit. All routes and SSE behind auth; `setup_required` before setup.
4. LLM adapters for the `agent` capability: OpenAI, Anthropic, local (OpenAI-compatible). `DisabledCapability` with a clear message. `usage` recording, content-free logs, debug tracing switch with expiry.
5. Assistant graph with mode-based tool binding (agents.md §3). Tools in this epic: `register_movements`, `edit_fields`, `soft_delete`, `restore`, `undo_group`, `list_movements`, `get_record`, `propose_account`, `submit_plan` (stored only; plan cards arrive in Epic 10). Conversation history persisted.
6. `POST /messages` for text, streaming reply over SSE (`token`, `message_done`).
7. Mode switcher in the chat header (Pilot default). Planning tools are read-only already; plan execution is Epic 10.

## Out of scope

Review cards UI (Epic 3) — in this epic Pilot `proposed_change` items exist but are approved through a minimal "Approve / Reject" list in Settings → Debug, removed in Epic 3.

## Done when

- `docker compose up --build` on a clean machine leads to the setup screen; after setup, the chat works with only the agent capability configured.
- "Lunch 12 euros" in Automatic registers an expense of 1200 minor units on the default account with `account_source=default`; in Pilot it creates a proposed change only.
- "Took 100 from the ATM" with no Cash account produces an `account_proposal` in every mode (AC-5, first half).
- "Got paid 1800" registers income that never appears in spending.
- Keys are never returned unmasked; logs contain no message content.

## Tests to propose

Mode tool binding (Planning has no write tool — AC-8 third scenario); secret masking.

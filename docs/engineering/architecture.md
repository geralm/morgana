# Architecture

Implements AD-1 to AD-21 (`requirements.md` §12). This file says where things live and how they connect. Living copy of `docs/spec/architecture.md` (DL-167): this file wins where they differ, and changes in the same commit as the code it describes.

## 0. Changes since the MVP spec

Decided, and applied by the port phases below. A phase marked done is reflected in the sections after this one; the others still describe the code as it was.

| Decision | Changes | Phase |
| --- | --- | --- |
| DL-158 | SQLite is the only store; the CSV adapter, its parity checks and the store choice at setup go (§3, §4) | 2, done |
| DL-162 | `secret.key` moves to its own named volume, `keys` (§4) | 2, done |
| DL-169, DL-170 | Wiring split per context in `composition/`; single-area readers take a read view, writers keep the whole unit of work (§1) | 3, done |
| DL-159 | An exact match that reads other values or products opens a card; nothing read is dropped | 3, done |
| DL-160, DL-170 | "Same purchase?" only for a typed entry against a document, or alike documents of one merchant | 3, done |
| DL-161 | An undated photo takes its capture date, or its card offers the day it was sent | 3, done |
| DL-163, DL-171 | Backups download as `.mor` files: the DL-157 zip, no password; restore takes `.mor` or `.zip` | 4a, done |
| DL-171 | Every route declares its response; `backend/openapi.json` is the contract (§1) | 4a, done |
| DL-171 | Cards travel as keys and values; the frontend words them (§8) | 4a, done |
| DL-171 | Charts only when the owner asks; a `run_python` result can be charted | 4a, done |
| DL-171 | Typed frontend client generated from `openapi.json`, once the generator supports TypeScript 7 | later |
| DL-174 | Chat, dashboard and settings polish: message box, Enter on touch screens, logo, glowing trend line, settings groups | done |
| DL-175 | Activity words, mode menu in the message box, conversations named from their first message, feedback to the team's relay, legal placeholder (§1, §4) | done |
| DL-176 | Relay tests and smoke test; a failed provider call names its reason with a help list; logo on login and setup | done |
| DL-175 | Conversation threads: + New, a second sidebar with a toggle, delete on wide screens and phones | later |
| DL-177 | FSL-1.1-ALv2 license, trademark policy, Terms of Use accepted at setup and recorded on the user, contribution agreement (§1) | done |
| DL-178 | 👍/👎 on replies, a content-free metric per reply, anonymous usage details with feedback when ticked (§1, docs/DIAGNOSTICS.md) | done |
| DL-180 | Setup: welcome, how to start, account with currency and time zone lists, one AI step with an optional photo model on the same key | done |
| DL-181 | Desktop app (Tauri shell, backend as sidecar, no Docker), the tab named Morgana with its mark, a four-stage pipeline (§1) | in progress |
| DL-182 | Desktop updates (the shell offers a newer published version; the database is copied first), the deploy stage prepared and switched off | in progress |
| DL-173 | Users log in with email and password; identities per login method; `set-login` as the way back in (§5) | done |
| DL-172 | One dark brand theme with gradients; every colour, shape and font in `theme/theme.css`; Satoshi served from a local, git-ignored folder | 4b, done |

## Target of the port

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../images/target-architecture-dark.svg">
  <img alt="Target architecture: web app, API, ledger, ingestion worker, agent, query engine, LLM gateway, sandbox runner, over a platform of database, object storage and outbox" src="../images/target-architecture.svg" width="760">
</picture>

Every box maps to a port or seam that exists today, so the split moves code without rewriting rules.

| Phase | Scope |
| --- | --- |
| 0 | Decisions and docs: DL-158 to DL-167, rule 15, `docs/engineering/` |
| 1 | Pipeline: the CI walking skeleton and an import-boundary check (DL-168) |
| 2 | Storage: SQLite only, one SQL transaction per unit of work, key volume, restore drill (DL-169) |
| 3 | Write path, ingestion and agent: `RegistrationWorkflow` out of `OperationsService`, command policies, card renderers, `main.py` split per context with one unit of work per context, DL-159 to DL-161 |
| 4 | Frontend and brand. 4a: response contracts, translation layer, charts from rows, `.mor` backups (DL-171). 4b: design stage, restyle only (DL-172) |
| 5 | New specs: reminders and shopping lists (DL-164), then feedback and telemetry (DL-165) |

## 1. Repository layout

```
finance-assistant/
├── AGENTS.md
├── docker-compose.yml
├── docs/spec/
├── desktop/                       # the desktop app (DL-181): Tauri shell (src-tauri/, updater DL-182), loading screen, branding
│   └── sidecar/                   #   images, the backend's PyInstaller recipe and smoke.py
├── infra/                         # test machines (Vagrantfile), Ansible playbooks, upgrade_check.py (DL-181)
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── openapi.json               # the API contract, written by `python -m app.devtools openapi` (DL-171)
│   ├── libs/docingest/            # owner's library, vendored or as a git submodule; pip install -e
│   └── app/
│       ├── main.py                # create_app() + Container: builds the context modules in order
│       ├── composition/           # one module per context: Platform, Ledger, Intake, Insights, Agent, Api
│       ├── desktop/               # `python -m app.desktop`: the desktop app's sidecar; app-data folders, one instance,
│       │                          #   127.0.0.1 on a free port, serves the web app itself (APP_WEB_DIR) (DL-181);
│       │                          #   copies the database before a new version opens it (DL-182)
│       ├── shared/                # Result, ErrorType, ErrorDetail, TextNormalizer, Clock, IdGenerator (conventions.md)
│       ├── config/                # settings model, instance setup state
│       ├── domain/
│       │   ├── models/            # entities, value objects, enums
│       │   └── rules/             # validators and policies (VAL-*, INV-*), CardNumberMasker
│       ├── application/
│       │   ├── auth/              # users and identities, password login, sessions, account (DL-173)
│       │   ├── conversation/      # conversations, their messages, the title from the first message (DL-175); MessageRating (DL-178)
│       │   ├── support/           # FeedbackSender: stars and words to the team, masked, 5 an hour (DL-175);
│       │   │                      #   TurnMetrics per reply, DiagnosticsReport: counts only, sent when ticked (DL-178)
│       │   ├── operations/        # THE write path: executor, registration workflow, commands with their
│       │   │                      #   mode policy (command_policy.py), audit, undo, purge
│       │   ├── query/             # query engine: fixed analysis operations
│       │   ├── matching/          # duplicate and match rules
│       │   ├── classification/    # hint lookup, suggestion building
│       │   ├── review/            # review items, card versions, resolution; cards/: one renderer per kind,
│       │   │                      #   card text as CardKey messages (card_key.py, card_message.py, card_wording.py)
│       │   ├── plans/             # plan model, re-validation, executor
│       │   ├── ingestion/         # pipeline steps that do not need an LLM (masking, checks)
│       │   └── events.py          # domain events published to the SSE bus
│       ├── agents/
│       │   ├── ingestion/         # IngestionGraph class + nodes/ (one callable class per node)
│       │   ├── assistant/         # AssistantGraph class; ActivitySteps: tool → activity step key (DL-175)
│       │   ├── tools/             # one class per tool group (ReadTools, WriteTools, ...)
│       │   ├── binding.py         # ToolBinder: tool set per mode
│       │   └── prompts/
│       ├── ports/                 # Protocol classes only (see ports.md); read_views.py: per-area reads
│       ├── adapters/
│       │   ├── persistence/sqlite/
│       │   ├── storage/local/
│       │   ├── storage/minio/
│       │   ├── llm/openai/  llm/anthropic/  llm/local/   # local = OpenAI-compatible endpoint
│       │   ├── parser/docingest/
│       │   ├── photo/             # a photo's capture date from EXIF (Pillow, DL-161)
│       │   ├── sandbox/subprocess/
│       │   ├── support/           # HttpFeedbackRelay: posts feedback to APP_FEEDBACK_URL (DL-175)
│       │   └── secrets/
│       └── api/
│           ├── controllers/       # one controller class per REST group (api.md), each on a ContractRouter
│           ├── schemas/           # the response models every route declares (DL-171)
│           ├── contract_route.py  # ContractRoute: in tests, each JSON response is checked against its model
│           ├── result_http_mapper.py  # ResultHttpMapper: Result → HTTP response
│           ├── sse.py             # SseStream class
│           └── auth.py            # SessionAuthenticator class
└── frontend/
    ├── Dockerfile
    ├── package.json  pnpm-lock.yaml
    ├── public/fonts/          # Satoshi woff2, placed by each instance; git-ignored (licence, DL-172)
    └── src/   (see frontend.md); shared/i18n/: UI words, card words (cards.en.ts, cards.es.ts), MessageText;
               theme/theme.css: every colour, gradient, shape and font (DL-172); styles.css: components only;
               theme/logos/: the logo files, drawn only by shell/BrandLogo (DL-174); shared/Icon: every icon
tools/feedback-relay/          # Cloudflare Worker the team deploys: feedback (+ diagnostics.json) → Discord; not in any image (DL-175)
docs/DIAGNOSTICS.md            # every field of the anonymous usage details; a test keeps it complete (DL-178)
LICENSE.md  CONTRIBUTING.md     # license and contributions; docs/TRADEMARKS.md and docs/THIRD-PARTY-NOTICES.md: brand and dependencies (DL-177)
frontend/src/legal/TERMS.md    # the Terms of Use the app shows and records as accepted (DL-177)
```

Dependency direction (enforced by review, and later by an import-lint check if the owner approves):

```
api ──► application ──► domain
agents ─► application      application ──► ports ◄── adapters
every layer may import shared/; shared/ imports nothing from the app.
main.py and composition/ wire adapters into ports. Only main.py imports composition/; nothing imports main.py.
```

## 2. Containers

`docker-compose.yml` defines:

| Service | Image | Ports | Volumes | Notes |
| --- | --- | --- | --- | --- |
| `backend` | `backend/Dockerfile` | 8000 (internal) | `data:/app/data`, `files:/app/files`, `keys:/app/keys` | Single worker (AD-13). docingest models are provisioned at build time (`python -m docingest.infrastructure.provisioning /opt/models --lang spa,eng`). |
| `frontend` | `frontend/Dockerfile` | 8080 → host | none | Serves the static build and proxies `/api` to `backend:8000`, so the browser talks to one origin. |
| `minio` | optional profile `minio` | 9000 internal | `minio:/data` | Started only with `docker compose --profile minio up`. |

The host exposes only the frontend port. HTTPS is the owner's responsibility (AD-18); document it in the root README.

### Backend image

- Base: `python:3.11-slim` plus Tesseract and the system libraries docling needs.
- Two OS users: `app` (runs the server, owns `/app/data`, `/app/files` and `/app/keys`, mode 0700) and `sandbox` (no home, no access to those folders or the code's config).
- The server runs as `app`. Launching the sandbox subprocess as `sandbox` needs the `SETUID` and `SETGID` capabilities only: add them with `cap_add` in Compose and drop all others (`cap_drop: [ALL]`). Never run the server as root.

## 3. Persistence

- `IUnitOfWork` + repositories (ports.md), over one SQLite file, `/app/data/finance.db`, in WAL mode (DL-158). Setup creates the file; nothing exists before it.
- **One transaction per unit of work** (`adapters/persistence/sqlite/`): a writing unit begins with `BEGIN IMMEDIATE`, a reading one with `BEGIN` (one snapshot). Leaving without `commit()` rolls back (NFR-3).
- **Queries run in SQL:** `SqlFilter` turns a domain `Filter` and `order_by` into `WHERE` and `ORDER BY`, with Python's rules for empty values; ties keep creation order. No read loads a whole table unless it asks for every row.
- One process-wide `asyncio.Lock` serializes units of work, and the app refuses a second worker (AD-13, DL-34).
- The schema follows the domain models: a field added later becomes a new empty column; a removed field's column stays, unused.

## 4. Configuration and setup

- **Bootstrap config** (environment, set in Compose, not secret): data, files and keys paths, port, log level, and the feedback relay's address (`APP_FEEDBACK_URL`, from a git-ignored `.env`; empty = feedback off, DL-175). Nothing else.
- **Instance settings** (stored through the repository, editable in the app): storage adapter and MinIO endpoint, provider per capability, model names, OCR languages, home currency, default account, mode, debug tracing expiry.
- **Secrets** (API keys, MinIO credentials) go through `ISecretStore`. Implementation: a 32-byte key generated at first start in `/app/keys/secret.key` (mode 0600, owner `app`), on its own volume so a copy of the data volume does not hold it (DL-162). An instance set up earlier moves its `/app/data/secret.key` there at the next start: copied, synced, compared, then deleted; two different keys stop the start; secrets encrypted with it (AES-GCM or Fernet) in `/app/data/secrets.enc`. The API returns secrets only masked (`sk-…a1b2`).
- **First launch:** while no owner exists, every route except `/api/setup/*` returns `409 setup_required`. Setup creates the owner password (argon2 or bcrypt hash), then capability providers. A capability may be left empty; its input type is then disabled with a clear message (A22).

## 5. Authentication

```
user ◄── user_identity (provider, subject)     password today: subject = email, secret = argon2id hash
  ▲          │                                  later: google, github … one more identity, same user
  │          ▼
session ◄── PasswordLogin / an IIdentityProvider later ──► SessionIssuer
```

- Users log in with email and password (DL-173). `UserDirectory` is the only writer of users and identities; no audit
  (DL-41). Emails are lowercased and unique. Passwords are kept only as argon2id hashes, with their salt.
- `PasswordLogin` answers the same for a wrong password and an unknown email, and checks a hash either way; failed
  logins are throttled (5 per minute). `SessionIssuer` opens the session: server-side, sent as an `HttpOnly`,
  `SameSite=Strict` cookie (`Secure` over HTTPS), 90 days sliding, listed and revocable in Settings.
- Every REST route and the SSE stream require a session; each session belongs to one user (`request.state.session.user_id`).
- `/api/me`: the user's own email, display name and password. `/api/accounts` is the money accounts.
- No password recovery yet. The way back in is `python -m app.devtools set-login`, run on the server (backend stopped).
- Later, on these seams: recovery by email (`email_verified_at`, a reset-token table, an `IEmailSender` port), OAuth
  (an `IIdentityProvider` port per provider), more users and shared workspaces (a workspace with members and roles;
  financial tables gain a workspace then). Nothing is scoped by user today.

## 6. Sandbox (AD-14, A21)

`ISandbox.run(code, tables, limits)`:

1. Reject the code unless every import is in the allowlist: `pandas, numpy, math, statistics, datetime, decimal, collections, itertools, json`.
2. Write the input tables as one JSON file in a fresh temp directory readable only by `sandbox`.
3. Start `python -I` as user `sandbox` with an empty environment, cwd = that directory, `RLIMIT_CPU` 10 s, `RLIMIT_AS` 512 MB, wall timeout 20 s.
4. The code reads `input.json` and prints one JSON result to stdout. Anything else is an error.
5. Delete the temp directory. Return result, stdout (truncated), error.

Limits are settings with these defaults.

## 7. Observability (AD-21)

- Structured JSON logs: event name, ids, timings, error codes, capability, provider, model, input and output tokens, estimated cost. **No content.**
- A `usage` table records tokens and cost per call; Settings shows totals per capability and month.
- **Debug tracing** (Settings switch with an expiry, default 7 days): stores prompts and responses locally in `/app/data/traces/`, deleted automatically at expiry and included in permanent deletion.

## 8. Localization

- The assistant answers in the user's language (NFR-13). UI strings live in one file per language; start with English and Spanish.
- Cards are worded in the frontend (DL-171). The backend sends each card text as a `CardKey` and its values; `MessageText` words it in
  the owner's card language (DL-48). A new card key goes into `CardKey`, `cards.en.ts` and `cards.es.ts` in the same change.
- Texts stored in chat messages (plan outcomes, reminders, retry notices) are worded by the backend's `CardText` when they are stored.
- docingest OCR languages come from settings (default `spa,eng`).

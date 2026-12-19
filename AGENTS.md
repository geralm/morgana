# AGENTS.md

Instructions for any coding agent working in this repository. Read this file fully before every session.

## What we are building

A self-hosted, single-owner personal finance assistant engine. The owner sends receipts, invoices, PDFs, text and voice notes; the app turns them into reliable financial records and answers questions about them in a chat and a dashboard.

The living engineering docs are in `docs/engineering/`: start with `docs/engineering/README.md`. The MVP specification in `docs/spec/` is the record of product behavior; `docs/spec/decisions-log.md` holds every decision made since.

## How to work

0. **Follow the workflow in `docs/engineering/workflow.md`.** No code is written until the owner approves a plan.
1. **Work one port phase at a time**, in the order of `docs/engineering/architecture.md` ("Target of the port"). The MVP epics in `docs/spec/epics/` are done.
2. **Read the living docs and every spec file the change touches** before writing code.
3. **Never invent product behavior.** If the spec does not say what should happen, stop and ask the owner. When the owner answers, add the decision to `docs/spec/decisions-log.md` in the same change.
4. **Requirement IDs are the contract.** Cite them (e.g. `FR-DUP-3`, `INV-5`) in commit messages and in code comments where a rule is enforced.
5. At the end of a change, list each done-when item of its plan and how you verified it.
6. **Follow the project patterns**: The coding and documentation has defined engineering standards to provide the agent a guidelines. 
 
## Non-negotiable rules

These hold in every change. If a task seems to require breaking one, stop and ask.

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
| 15 | **Never lose information.** Every value an input states is kept: as a value, as a review card, or in its evidence. A differing value opens a card; it is never dropped. | DL-159 |

## Tests

- Do **not** create test files unless the owner approves them.
- When a test matters (a rule from the table above, a financial calculation, a matching rule), **propose it**: name it, say what it checks and why, and wait for approval.
- Unit and integration test suites start once the app takes shape (the owner will say when).

## Dependencies

- Backend: Python 3.11+, FastAPI, LangGraph. Frontend: React + TypeScript with **pnpm**.
- Keep dependencies minimal. Ask before adding any dependency that is not named in the spec.
- The document reader is the owner's **docingest** library. Do not reimplement document parsing.

## Commands

Add to these as later epics create commands.

```
docker compose up --build -d                       # build and run backend + frontend (http://localhost:8080)
docker compose ps                                  # service status and health
docker compose logs -f backend                     # backend logs
docker compose down                                # stop; keeps the data and files volumes
curl -s localhost:8080/api/health                  # health through the frontend proxy → {"status":"ok"}
docker compose run --rm backend python -m <module> # backend one-off commands (runs as user app)
docker compose run --rm backend python -m app.devtools --help   # dev CLI: run, list, history (stop the server first)
docker compose run --rm backend python -m app.devtools sandbox-check   # Python sandbox limits and refusals (~15 s; exit 0 = all pass)
docker compose stop backend && docker compose run --rm backend python -m app.devtools set-login && docker compose start backend   # forgot the password: set the email and a new one (DL-173)
docker compose run --rm -v "$PWD/backup.mor":/tmp/backup.mor:ro backend python -m app.devtools restore-drill /tmp/backup.mor   # a real backup (.mor or .zip) restores (temporary folders; exit 0 = same)

# Desktop app (DL-181): the backend frozen and smoke-checked in a throwaway container (Linux; the .dmg and .exe are
# built by CI on macOS and Windows, desktop-build.yml). Build the web app first (frontend: pnpm build → frontend/dist).
docker run --rm -v "$PWD":/repo:ro -v "$PWD/frontend/dist":/web:ro ghcr.io/astral-sh/uv:python3.11-bookworm-slim sh -c 'apt-get update -qq && apt-get install -y -qq binutils >/dev/null && cp -r /repo /w && cd /w/backend && UV_PROJECT_ENVIRONMENT=/tmp/venv uv sync --frozen -q --group desktop && MORGANA_WEB_DIR=/web UV_PROJECT_ENVIRONMENT=/tmp/venv uv run --frozen pyinstaller ../desktop/sidecar/morgana-backend.spec --noconfirm --log-level WARN --distpath /dist --workpath /build && python3 ../desktop/sidecar/smoke.py /dist/morgana-backend/morgana-backend'
# The same with the document reader, as CI builds it (~10 min; models cached in .local/models, git-ignored): run it
# before pushing a change to the spec or the reader's packages: it finds the modules PyInstaller missed, and smoke.py reads a sample PDF
mkdir -p .local/models && docker run --rm -v "$PWD":/repo:ro -v "$PWD/frontend/dist":/web:ro -v "$PWD/.local/models":/models ghcr.io/astral-sh/uv:python3.11-bookworm-slim sh -c 'apt-get update -qq && apt-get install -y -qq binutils >/dev/null && cp -r /repo /w && cd /w/backend && export UV_PROJECT_ENVIRONMENT=/tmp/venv && uv sync --frozen -q --group desktop --extra reader && { [ -n "$(ls /models)" ] || uv run --frozen python -m docingest.infrastructure.provisioning /models --lang spa,eng; } && MORGANA_WEB_DIR=/web MORGANA_MODELS_DIR=/models uv run --frozen pyinstaller ../desktop/sidecar/morgana-backend.spec --noconfirm --log-level ERROR --distpath /dist --workpath /build && python3 ../desktop/sidecar/smoke.py /dist/morgana-backend/morgana-backend'
docker run --rm -v "$PWD":/repo:ro -w /repo rhysd/actionlint:latest   # the workflows
# Test machines (infra/, DL-181): your Mac with Vagrant + VMware Fusion and ansible-core
cd infra && vagrant up windows && cd ansible && ansible-galaxy collection install -r requirements.yml && ansible-playbook install_and_smoke.yml -l windows -e installer=<path to setup.exe>

# Feedback relay (DL-175): deploy once, then set APP_FEEDBACK_URL in .env (git-ignored) and `docker compose up -d`
cd tools/feedback-relay && npx wrangler deploy && npx wrangler secret put DISCORD_WEBHOOK_URL
tools/feedback-relay/smoke-test.sh                 # live chain: posts ONE message to Discord; exit 0 = sent and guarded (DL-176)
docker run --rm -v "$PWD/tools/feedback-relay":/r:ro -w /r node:22-alpine node --test worker.test.mjs   # the relay's rules

# Third-party notices (DL-177): list dependency licenses after changing dependencies; update docs/THIRD-PARTY-NOTICES.md and flag any GPL/AGPL/LGPL
docker run --rm -v "$PWD/backend":/src:ro ghcr.io/astral-sh/uv:python3.11-bookworm-slim sh -c 'cp -r /src /w && cd /w && UV_PROJECT_ENVIRONMENT=/tmp/venv uv sync --frozen -q --no-dev --extra reader && uv pip install -q --python /tmp/venv/bin/python pip-licenses && /tmp/venv/bin/pip-licenses --format=markdown --order=license'
docker run --rm -v "$PWD/frontend":/src:ro node:22-alpine sh -c 'cp -r /src /w && cd /w && rm -rf node_modules && corepack enable && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 pnpm install --frozen-lockfile --silent && pnpm licenses list --prod'

# API contract (DL-171): rewrite backend/openapi.json after changing a response, in a throwaway container
docker run --rm -v "$PWD/backend":/src ghcr.io/astral-sh/uv:python3.11-bookworm-slim \
  sh -c 'cd /src && UV_PROJECT_ENVIRONMENT=/tmp/venv uv sync --frozen -q && /tmp/venv/bin/python -m app.devtools openapi openapi.json'

# Tests (pytest is dev-only, DL-36): a throwaway container on a copy of backend/, nothing installed on the host
# (the diagnostics test reads docs/DIAGNOSTICS.md, mounted beside the copy)
docker run --rm -v "$PWD/backend":/src:ro -v "$PWD/docs":/docs:ro ghcr.io/astral-sh/uv:python3.11-bookworm-slim \
  sh -c 'cp -r /src /w && cd /w && UV_PROJECT_ENVIRONMENT=/tmp/venv uv sync --frozen -q && /tmp/venv/bin/python -m pytest -q -p no:cacheprovider'

# Lint and types, the CI gate (DL-168), in the same kind of throwaway container
docker run --rm -v "$PWD/backend":/src:ro ghcr.io/astral-sh/uv:python3.11-bookworm-slim \
  sh -c 'cp -r /src /w && cd /w && UV_PROJECT_ENVIRONMENT=/tmp/venv uv sync --frozen -q && uv run --frozen ruff check app tests && uv run --frozen mypy app'

# Frontend tests: Node's own test runner (no dependency), in a throwaway container
# (the card-key test reads backend/openapi.json, mounted beside the copy)
docker run --rm -v "$PWD/frontend":/src:ro -v "$PWD/backend/openapi.json":/backend/openapi.json:ro node:22-alpine \
  sh -c 'cp -r /src /w && cd /w && rm -rf node_modules && corepack enable && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 pnpm install --frozen-lockfile --silent && pnpm test'

# Lock files: generated in throwaway containers, nothing installed on the host
docker run --rm -v "$PWD/backend":/work -w /work ghcr.io/astral-sh/uv:python3.11-bookworm-slim uv lock
docker run --rm -v "$PWD/frontend":/work -w /work node:22-alpine \
  sh -c 'corepack enable && COREPACK_ENABLE_DOWNLOAD_PROMPT=0 pnpm install --lockfile-only'
```

Never run `docker compose down -v`, `docker volume rm` or `docker system prune` without the owner's approval.

## Repository layout

See `docs/engineering/architecture.md` §1.

## Coding Patterns
Engineering Standards
1. Before implementing a feature, inspect the existing architecture and identify the responsible module.
2. Reuse existing domain models, services and interfaces whenever possible.
3. Do not duplicate existing business logic.
4. Do not introduce new abstractions unless they solve a clearly identified problem.
5. Keep business logic separate from infrastructure and presentation concerns.
6. Respect module boundaries and dependency direction.
7. Implement one cohesive change at a time.
8. Prefer explicit, descriptive names over generic abstractions.
9. Do not silently modify public interfaces or domain contracts.
10. Update architecture documentation when a change modifies module responsibilities or dependencies.
11. Explain architectural trade-offs and relevant alternatives.
12. Run relevant tests and report what was not verified.

## Writting specifications

### Write from the reader's state

Everything you write here outlives the context that produced it, and the
reader gets only what their artifact carries: a comment's reader sees the
file at one commit; a commit message's reader sees the commit and its
parent, so the change itself is visible but nothing else is. Neither
reader has the conversation, the review thread, or the session that
produced the text. Reference only what your reader can see; if a
referent lives anywhere else, restate it or drop it. This applies to
examples too: an example must exhibit its pattern within its own text,
not point at an instance the reader cannot see. The rules below are
applications of this one.

### Code comments

Comments justify the current state of the code; commit messages justify the
change. Write every comment for a reader who has only ever seen this version
of the file: it should read the same whether the line was written today or
ten years ago. Never reference a value or approach that exists only in the
version you replaced ("3d, not 7d", "no longer uses X"). Mentioning an
alternative is good only when it is still live — the default a maintainer
would otherwise reach for, or sibling code elsewhere in the file — and then
name the referent explicitly rather than leaving a bare "not X".

### Writing for human readers

You can read a paragraph as cheaply as a phrase; a human cannot. Comments,
commit messages, and docs are read by people scanning, so ask first: "is
this important enough to slow every future reader down?" If it is, shape it
to be scanned — conclusion in the first few words, one idea per line, each
fact on or beside the line it governs. Serialize your conclusions, not your
reasoning; the full chain belongs in the commit message.

State the important thing directly, once. Two sentences that partly
restate each other mean you have not yet found the underlying fact — name
it, and the restatements either follow from it or vanish ("entries are
refreshed by builds" plus a "but skip failed builds" caveat collapse into
"successful builds refresh every entry"). Every connection left implicit
between sentences is integration work pushed onto the reader. Brevity is the symptom of
directness, not the goal: chase the direct statement and concision
follows.

### Commit messages

Use Conventional Commits (`type: short description`). Follow the 50/72 rule
as best effort — clarity wins over the character limits. Be succinct and
omit unnecessary information.

The subject covers everything the commit does; when no honest subject
can, split the commit. The body adds the why — never a restatement of
the subject or the diff, and never the process that produced the change
("I missed a callsite" is journey; "two callsites still assumed the old
semantics" is the fact). A subject alone is fine when the why is evident
from the diff.

### Pushing and pull requests

Do not push, and do not open a pull request, until a human has reviewed the
changes and explicitly vouched for them. Commit locally and report instead.
An approval covers only the push it was given for; do not reuse it for
later changes.
# Workflow

Every change moves through the same gates: **read → plan → stop → build in steps → verify → report → stop.** No code is written until the owner approves a plan. If you are unsure whether something needs approval, it does.

## 1. Read

Before planning, read:

1. `AGENTS.md`: the non-negotiable rules.
2. `docs/engineering/README.md` and the living docs it lists.
3. `docs/spec/decisions-log.md`: decisions newer than the spec.
4. The spec files the change touches (`docs/spec/requirements.md` for behavior, `operations.md`, `agents.md`, `api.md`, …).
5. The code of the module that owns the change.

## 2. Plan, then stop

The plan names, before any code:

- the requirement or DL IDs it implements, and what is out of scope;
- every class created or changed: layer, path, one-sentence responsibility, public methods with their `Result` types;
- the steps in order, each with the files it touches and how it is verified;
- dependencies to add, with the reason (or "none");
- the tests worth proposing (not written);
- questions, each with options and a recommendation.

Template:

```
## <phase or change> — title
Scope: IDs covered; out of scope
## Classes
| Class | Layer / path | Responsibility | Public methods → Result types | Enforces |
## Steps
1. … (files, commands, how verified)
## Dependencies to add — or "none"
## Tests to propose
## Questions
```

## 3. Build in steps

After approval, one step at a time. After each step, post a checkpoint:

```
## Step k of n — title
Done: files changed
Verified: commands run and their real output (trimmed)
Deviations from the plan: none | what and why
Observations: anything noticed outside scope
Next: step k+1
```

Wait for "continue", unless the owner approved running the whole plan; then keep going and still post each checkpoint.

## 4. Verify and report

Run what you changed and report real output. Before reporting, the CI checks must pass locally (commands in `AGENTS.md`):

The pipeline has four stages (DL-168, DL-181):

```
 push / PR      main             tag v1.2.0-rc.1                 tag v1.2.0
 1 build    →   2 staging    →   3 deploy                    →   4 release
 ci.yml         staging.yml      deploy.yml                      release.yml
 lint, types,   every test,      the owner's runner: previous    installers, SHA256SUMS,
 critical       images,          release + REAL backup →         a DRAFT release after the
 tests, web,    installers on    candidate on a Vagrant box;     `release` environment's
 sidecar        clean machines,  the data must be the same       approval; the owner publishes
 freezes        smoke check
```

- every push runs `ci.yml`: ruff, mypy on the gated packages, the critical tests, the frontend build, the relay tests, and the desktop backend frozen and smoke-checked (`desktop/sidecar/smoke.py`);
- main runs `staging.yml`: the whole suite and both images; the `.dmg` and `.exe` (`desktop-build.yml`, with the sandbox check on each OS); each is installed on a clean machine and smoke-checked there. Only a commit with all green is a candidate;
- a `v*-rc.N` tag runs `deploy.yml` on the owner's self-hosted runner: `infra/ansible/upgrade.yml` installs the previous release on the Vagrant Windows box, restores the owner's backup, installs the candidate and compares every stored row and file (`infra/upgrade_check.py`); the backup never leaves that machine;
- a `v*` tag runs `release.yml`: after approval, a draft GitHub Release with the installers and their checksums.

A phase that makes a package type-clean removes it from the mypy ignore list in `backend/pyproject.toml`. A new critical test (one that holds a rule of `AGENTS.md`) joins the list in `ci.yml`.

Then:

```
## <change> — result
| Done-when | Status | How verified |
What was not verified, and why
Open issues and risks
Tests proposed (name — what — why)
Decisions to log
```

## 5. Stop and ask when

- The spec and the decisions log are silent, ambiguous or contradictory about behavior.
- A task seems to need breaking a rule in `AGENTS.md` or `conventions.md`.
- You need a dependency, a file location or a class the plan did not include.
- A proposed value from the decisions log is about to be used and the owner has not confirmed it.
- A command fails twice for the same reason.

Give the options and your recommendation, and wait. When the owner decides, append the decision to `docs/spec/decisions-log.md` in the same change.

## 6. Safety

- `docs/spec/` changes only by appends to `decisions-log.md`. `requirements.md` never changes.
- No destructive command without the owner's approval: deleting files you did not create in this step, `git reset --hard`, `git push --force`, rewriting history, `docker compose down -v`, `docker volume rm`, `docker system prune`.
- Secrets are never committed, never put in `.env` files in the repo, never printed.
- No new dependency beyond those named in the spec or approved in a plan.
- No test files without approval: propose them.
- Stay in scope; note anything else under "Observations".

## 7. Git

- One branch per phase or change: `epic/port-NN-<name>`, `fix/<name>`.
- Small commits in Conventional Commits form, citing IDs where a rule is enforced (`fix: FR-DUP-4 asks only across sources`).
- Commits carry the owner's git identity and no agent `Co-Authored-By` trailer.
- Never push, merge or open a pull request until the owner asks.

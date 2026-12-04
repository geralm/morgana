# Specification index

This folder is the complete specification for the coding agent. Product behavior is defined in `requirements.md`; everything else here explains how to build it.

| File | What it defines |
| --- | --- |
| `requirements.md` | Product vision, functional and non-functional requirements, flows, validation rules, backlog, acceptance criteria, architecture decisions. **The source of truth for behavior.** |
| `architecture.md` | Repository layout, containers, layers, configuration, auth, sandbox, observability |
| `conventions.md` | Class-based organization, the `shared/` directory, the `Result` pattern and error codes |
| `data-schema.md` | Every entity, field, type and enum; CSV and SQLite layout |
| `ports.md` | Interface of every port, with method signatures |
| `operations.md` | Operations layer commands, mode enforcement, matching, hints, undo, query engine |
| `agents.md` | LangGraph graphs, tools per mode, extraction schema, prompt rules |
| `api.md` | REST endpoints, SSE events, card contract |
| `frontend.md` | Frontend structure, screens and card components |
| `decisions-log.md` | Decisions made during implementation, appended as they happen |
| `epics/` | One implementation brief per epic, in build order |

## Adding `requirements.md`

The requirements are maintained in a Claude Doc. Export it once and keep the repo copy in sync:

1. Open the doc "AI Finance Assistant: Product Requirements".
2. Use the doc's **Export** menu → **Markdown**.
3. Save the file as `docs/spec/requirements.md`.

Two diagrams in the doc (capture flow, architecture at a glance) export as placeholders; their content is also described in text in the same sections.

## Precedence

When files disagree: `requirements.md` wins over every other file here, and `decisions-log.md` entries win over both when they are newer. Report any disagreement you find to the owner.

## ID reference

- `FR-*` functional requirements, `NFR-*` non-functional, `INV-*` invariants, `VAL-*` validation rules, `OPS-*` operational failures, `AC-*` acceptance criteria — all in `requirements.md`.
- `AD-*` architecture decisions — `requirements.md` §12.
- `A*` assumptions adopted during discovery — `requirements.md` §5.3 and §12.8.

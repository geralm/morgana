# Code conventions

How code is organized and how errors flow. These rules apply to every change, next to the rules in `AGENTS.md`. Living copy of `docs/spec/conventions.md` (DL-167): this file wins where they differ.

## 1. Everything lives in a class with one responsibility

- **No free helper functions spread across modules.** Behavior belongs to a class named after its responsibility, placed in the layer that owns it.
- A class does one thing. If its description needs "and", split it.
- Group related behavior in one cohesive class instead of several loose functions. Example: text normalization, card-number masking and money parsing are three classes (`TextNormalizer`, `CardNumberMasker`, `MoneyParser`), not a `utils.py` of functions.
- **Forbidden names:** `utils.py`, `helpers.py`, `misc.py`, `common.py`, or any module whose purpose is "things that did not fit elsewhere".
- Module-level code is limited to: class definitions, `Enum`s, dataclasses, constants, `Protocol`s, type aliases, and the single `create_app()` entry point in `main.py`.

Where each kind of class goes:

| Kind | Example classes | Location |
| --- | --- | --- |
| Cross-cutting building blocks with no business meaning | `Result`, `ErrorType`, `ErrorDetail`, `TextNormalizer`, `Clock`, `IdGenerator` | `backend/app/shared/` |
| Entities and value objects | `Movement`, `Item`, `Money`, `Period` | `domain/models/` |
| Business rules | `MovementValidator` (VAL-1–7), `CardNumberMasker`, `SpendingPolicy` (INV-3) | `domain/rules/` |
| Use cases and services | `OperationsService`, `ModeAuthorizer`, `MatchingService`, `HintService`, `QueryEngine`, `ReviewService`, `PlanExecutor` | `application/<area>/` |
| Commands | `RegisterMovementsCommand`, `SoftDeleteCommand` (dataclasses) + one `*Handler` class each | `application/operations/commands/` |
| Ports | `IUnitOfWork`, `IStorageProvider`, … (`Protocol` classes) | `ports/` |
| Adapters | `CsvUnitOfWork`, `SqliteUnitOfWork`, `DocingestParser`, `OpenAIVisionLLM` | `adapters/<port>/<impl>/` |
| Graph nodes | `StoreNode`, `ExtractNode`, `MatchNode` (callable classes, `__call__(state)`) | `agents/ingestion/nodes/` |
| Agent tools | one class per tool group: `ReadTools`, `WriteTools`, `PlanTools` | `agents/tools/` |
| Tool binding | `ToolBinder` | `agents/binding.py` |
| HTTP | one controller class per REST group (`MovementsController`) that registers its routes on an `APIRouter`; a `ResultHttpMapper` | `api/controllers/`, `api/` |
| Command policy | `CommandPolicy` on each command class: who may run it, what it proposes instead of failing (rule 3) | `application/operations/command_policy.py` |
| Card renderers | one `CardRenderer` per `ReviewKind`: title, body, option labels, evidence shown | `application/review/cards/` |
| Wiring | one module class per context (`LedgerModule`, `ApiModule`, …); `Container` builds them in order | `composition/`, `main.py` |

- Dependencies are passed to constructors (constructor injection). No global singletons except the `Container` instance built in `create_app()`.
- A new command declares its `policy`; the `ModeAuthorizer` reads it and keeps no lists of command types.
- A new `ReviewKind` needs its renderer in `CardBuilder._RENDERERS`, or the builder refuses to start.
- A service that only reads one area takes `IReadViews[<view>]` (`ports/read_views.py`), not the whole factory.
- Route handlers and graph nodes are thin: they translate input, call one service, and translate the `Result`.
- Spec text that writes `norm(x)` means `TextNormalizer.normalize(x)`.

## 2. The `Result` pattern

Expected failures are **returned, not raised**. Every service, port method and command handler returns a `Result`.

`backend/app/shared/result.py` is the canonical code. Its API:

| Member | Does |
| --- | --- |
| `Result.ok(value)` / `Result.fail(ErrorType, ErrorDetail)` | Build a success or a failure |
| `is_success`, `error` | Which side it is; `error` is `ErrorType.NONE` on success |
| `value` | The value, typed `T`. Reading it from a failure raises: a programmer error |
| `error_details` | The `ErrorDetail`, typed `E`. Reading it from a success raises |
| `propagate()` | This failure, typed for any caller's `Result`; raises on a success |

```python
found_result = await uow.movements.get(movement_id)
if not found_result.is_success:
    return found_result.propagate()
movement = found_result.value
```

The convention throughout the backend is `Result[T, ErrorDetail]`.

### Rules

1. **Return `Result` for expected outcomes**: not found, validation failures, conflicts, missing capability, provider or storage failure.
2. **Raise exceptions only for programmer errors** (broken invariants, impossible states). They are never caught to continue normally; the API boundary turns them into `INTERNAL_ERROR` and logs them.
3. **Adapters catch infrastructure exceptions** (I/O, database, HTTP to providers) at the adapter boundary and return `Result.fail(DATABASE_ERROR | INTERNAL_ERROR, ErrorDetail(...))`. No infrastructure exception crosses a port.
4. **Check before using**: never read `.value` without checking `.is_success`. Pass a failure up unchanged with `.propagate()`, unless the caller adds meaning.
5. **Validation failures carry the rule ID** in `ErrorDetail.code` (`"VAL-2"`, `"INV-1"`).
6. **No financial values or document content** in `ErrorDetail.message` (logs and AD-21).
7. **A variable holding a `Result` ends in `_result`** (DL-166), so it never reads as the value itself:

   ```python
   key_result = self.secret_key.fernet()
   if not key_result.is_success:
       return key_result.propagate()
   fernet = key_result.value
   ```

### Error codes used by the spec

| `ErrorType` | Typical `ErrorDetail.code` | HTTP status (`ResultHttpMapper`) |
| --- | --- | --- |
| `NOT_FOUND` | `not_found` | 404 |
| `VALIDATION_ERROR` | `VAL-1` … `VAL-7`, `invalid_input` | 422 |
| `UNAUTHORIZED` | `unauthorized`, `setup_required`, `mode_forbidden` | 401 (`setup_required`: 409, `mode_forbidden`: 403) |
| `CONFLICT` | `card_outdated`, `duplicate_document`, `plan_stale` | 409 |
| `DATABASE_ERROR` | `storage_failure` | 503 |
| `INTERNAL_ERROR` | `capability_unavailable` (424), `provider_failure` (502), `unexpected` (500) | as listed |

Agent tools convert a failed `Result` into a short JSON `{"error": code, "message": ...}` for the LLM; they never pass stack traces or raw exceptions to the model.

## 3. Naming and files

- One public class per module as the default; small related value objects may share a module.
- Ports are named `I<Name>`; their adapters `<Tech><Name>` (`CsvUnitOfWork`, `MinioStorageProvider`).
- Python: type hints everywhere, `from __future__ import annotations` allowed, dataclasses for value objects and commands.
- API routes (DL-171): each controller uses a `ContractRouter` and every route declares its `response_model`, an `ApiModel` in
  `api/schemas/`. A change to a response regenerates `backend/openapi.json` (`python -m app.devtools openapi openapi.json`).
- Card text (DL-171) is a `CardValue` built with `CardWording`, never a worded string: no joined sentences, no formatted money or dates.
- Styling (DL-172): colours, gradients, corner sizes and fonts are set only in `frontend/src/theme/theme.css`, in its order:
  palette, roles, effects, status, tags, shape, type. Components use roles (`var(--text)`), never the palette (`--brand-N`)
  and never a colour code; a test enforces it. Only `index.html`'s `theme-color` repeats the page colour, since a meta tag
  cannot read a variable.
- Icons and logo (DL-174): every icon is a line icon from `shared/Icon.tsx` (no emoji as icons, no icon library); the logo
  is drawn only by `shell/BrandLogo.tsx`, with its colour from a theme role and only its height set.
- TypeScript (frontend): the same spirit — components grouped by feature, one API client class per REST group, no shared "utils" grab-bag; formatting logic lives in named classes or modules under `src/shared/` (`MoneyFormatter`, `DateFormatter`).

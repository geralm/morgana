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
| Wiring | `Container` (builds adapters, services, graphs once) | `main.py` |

- Dependencies are passed to constructors (constructor injection). No global singletons except the `Container` instance built in `create_app()`.
- Route handlers and graph nodes are thin: they translate input, call one service, and translate the `Result`.
- Spec text that writes `norm(x)` means `TextNormalizer.normalize(x)`.

## 2. The `Result` pattern

Expected failures are **returned, not raised**. Every service, port method and command handler returns a `Result`.

`backend/app/shared/result.py` (canonical; create it exactly like this in Epic 1):

```python
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Generic, Optional, TypeVar

T = TypeVar("T")
E = TypeVar("E")


class ErrorType(Enum):
    NONE = "NONE"                   # No error occurred
    NOT_FOUND = "NOT_FOUND"         # Something doesn't exist
    VALIDATION_ERROR = "VALIDATION" # Something went wrong with the data
    UNAUTHORIZED = "UNAUTHORIZED"   # Not authorized
    INTERNAL_ERROR = "INTERNAL"     # Failed
    DATABASE_ERROR = "DATABASE"
    CONFLICT = "CONFLICT"


@dataclass(frozen=True)
class ErrorDetail:
    """Default error payload. `code` is a stable machine code (e.g. "VAL-2",
    "card_outdated", "capability_unavailable"); `message` is safe to show."""
    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


class Result(Generic[T, E]):
    """Outcome of an operation that can fail in an expected way.

    Success: is_success=True, value set, error=ErrorType.NONE.
    Failure: is_success=False, value None, error and error_details set.
    """

    def __init__(self, is_success: bool, value: Optional[T] = None,
                 error: ErrorType = ErrorType.NONE, error_details: Optional[E] = None):
        self.is_success = is_success
        self.value = value
        self.error = error
        self.error_details = error_details

    @classmethod
    def ok(cls, value: T) -> "Result[T, E]":
        return cls(is_success=True, value=value)

    @classmethod
    def fail(cls, error: ErrorType, error_details: E) -> "Result[T, E]":
        return cls(is_success=False, error=error, error_details=error_details)
```

The convention throughout the backend is `Result[T, ErrorDetail]`.

### Rules

1. **Return `Result` for expected outcomes**: not found, validation failures, conflicts, missing capability, provider or storage failure.
2. **Raise exceptions only for programmer errors** (broken invariants, impossible states). They are never caught to continue normally; the API boundary turns them into `INTERNAL_ERROR` and logs them.
3. **Adapters catch infrastructure exceptions** (I/O, database, HTTP to providers) at the adapter boundary and return `Result.fail(DATABASE_ERROR | INTERNAL_ERROR, ErrorDetail(...))`. No infrastructure exception crosses a port.
4. **Check before using**: never read `.value` without checking `.is_success`. Propagate a failure unchanged unless the caller adds meaning.
5. **Validation failures carry the rule ID** in `ErrorDetail.code` (`"VAL-2"`, `"INV-1"`).
6. **No financial values or document content** in `ErrorDetail.message` (logs and AD-21).
7. **A variable holding a `Result` ends in `_result`** (DL-166), so it never reads as the value itself:

   ```python
   key_result = self.secret_key.fernet()
   if not key_result.is_success:
       return key_result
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
- TypeScript (frontend): the same spirit — components grouped by feature, one API client class per REST group, no shared "utils" grab-bag; formatting logic lives in named classes or modules under `src/shared/` (`MoneyFormatter`, `DateFormatter`).

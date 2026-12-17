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
    """Default error payload. `code` is a stable machine code (e.g. "validation_failed" with `details.rule` "VAL-2",
    "card_outdated", "capability_unavailable"); `message` is safe to show."""
    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


class Result(Generic[T, E]):
    """Outcome of an operation that can fail in an expected way.

    Success: is_success=True, value set, error=ErrorType.NONE.
    Failure: is_success=False, error and error_details set.

    `value` and `error_details` are typed as present: check `is_success` first (conventions §2, rule 4).
    Reading the side that does not exist is a programmer error and raises.
    """

    def __init__(self, is_success: bool, value: Optional[T] = None,
                 error: ErrorType = ErrorType.NONE, error_details: Optional[E] = None):
        self.is_success = is_success
        self._value = value
        self.error = error
        self._error_details = error_details

    @property
    def value(self) -> T:
        if not self.is_success:
            raise AttributeError("value read from a failed Result; check is_success first")
        return self._value  # type: ignore[return-value]  # None only when T allows it (Result.ok(None))

    @property
    def error_details(self) -> E:
        if self.is_success:
            raise AttributeError("error_details read from a successful Result; check is_success first")
        return self._error_details  # type: ignore[return-value]  # always set by Result.fail

    def propagate(self) -> "Result[Any, E]":
        """This failure, typed for any caller's `Result[...]`: `return found.propagate()` (conventions §2, rule 4)."""
        if self.is_success:
            raise AttributeError("propagate() on a successful Result; only failures are passed up")
        return self

    @classmethod
    def ok(cls, value: T) -> "Result[T, E]":
        return cls(is_success=True, value=value)

    @classmethod
    def fail(cls, error: ErrorType, error_details: E) -> "Result[T, E]":
        return cls(is_success=False, error=error, error_details=error_details)

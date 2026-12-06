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

from __future__ import annotations

import dataclasses
import types
import typing
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, TypeVar

from app.shared.result import ErrorDetail, ErrorType, Result

T = TypeVar("T")


class _CodecError(Exception):
    """Internal signal for a value that does not fit its declared type.

    Never leaves this module: `from_dict` turns it into a failed Result.
    """

    def __init__(self, path: str, expected: str) -> None:
        super().__init__(path)
        self.path = path
        self.expected = expected


class DataclassCodec:
    """Converts dataclasses to plain JSON-compatible dicts and back.

    Used for audit snapshots (`before_json`, `after_json`), serialized commands
    (`proposed_operation_json`) and storage rows. Rules (data-schema.md §1):
    enums → their value; `date` → `YYYY-MM-DD`; `datetime` → ISO 8601 UTC with `Z`;
    `Decimal` → string; amounts stay `int` (never floats).
    """

    # ---- to plain values -----------------------------------------------------

    def to_dict(self, obj: Any) -> dict[str, Any]:
        if not (dataclasses.is_dataclass(obj) and not isinstance(obj, type)):
            raise TypeError(f"to_dict expects a dataclass instance, got {type(obj).__name__}")
        return {f.name: self.to_plain(getattr(obj, f.name)) for f in dataclasses.fields(obj)}

    def to_plain(self, value: Any) -> Any:
        if value is None or isinstance(value, (bool, int, str)):
            return value
        if isinstance(value, float):
            raise TypeError("Floats are not allowed in records (amounts are integer minor units)")
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, datetime):
            if value.tzinfo is None:
                raise TypeError("Naive datetimes are not allowed; use UTC")
            return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, Decimal):
            return str(value)
        if dataclasses.is_dataclass(value) and not isinstance(value, type):
            return self.to_dict(value)
        if isinstance(value, (list, tuple)):
            return [self.to_plain(v) for v in value]
        if isinstance(value, dict):
            return {str(k): self.to_plain(v) for k, v in value.items()}
        raise TypeError(f"Unsupported type in record: {type(value).__name__}")

    # ---- from plain values ---------------------------------------------------

    def from_dict(self, cls: type[T], data: dict[str, Any]) -> Result[T, ErrorDetail]:
        try:
            return Result.ok(self._build(cls, data, cls.__name__))
        except _CodecError as error:
            return Result.fail(
                ErrorType.VALIDATION_ERROR,
                ErrorDetail(
                    code="invalid_input",
                    message="A stored or submitted value does not match its expected type.",
                    details={"field": error.path, "expected": error.expected},
                ),
            )

    def _build(self, cls: type[T], data: Any, path: str) -> T:
        if not isinstance(data, dict):
            raise _CodecError(path, "object")
        hints = typing.get_type_hints(cls)
        kwargs: dict[str, Any] = {}
        for f in dataclasses.fields(cls):  # type: ignore[arg-type]
            if not f.init:
                continue
            if f.name in data:
                kwargs[f.name] = self._convert(hints[f.name], data[f.name], f"{path}.{f.name}")
            elif f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
                raise _CodecError(f"{path}.{f.name}", "a value")
        return cls(**kwargs)

    def _convert(self, hint: Any, value: Any, path: str) -> Any:
        origin = typing.get_origin(hint)
        args = typing.get_args(hint)

        if hint is Any:
            return value
        if origin in (typing.Union, types.UnionType):
            if value is None and type(None) in args:
                return None
            for candidate in (a for a in args if a is not type(None)):
                try:
                    return self._convert(candidate, value, path)
                except _CodecError:
                    continue
            raise _CodecError(path, " | ".join(getattr(a, "__name__", str(a)) for a in args))
        if origin is typing.Literal:
            if value in args:
                return value
            raise _CodecError(path, f"one of {list(args)}")
        if value is None:
            raise _CodecError(path, getattr(hint, "__name__", str(hint)))
        if origin in (list, tuple):
            if not isinstance(value, list):
                raise _CodecError(path, "list")
            item_hint = args[0] if args else Any
            items = [self._convert(item_hint, v, f"{path}[{i}]") for i, v in enumerate(value)]
            return items if origin is list else tuple(items)
        if origin is dict:
            if not isinstance(value, dict):
                raise _CodecError(path, "object")
            value_hint = args[1] if len(args) == 2 else Any
            return {k: self._convert(value_hint, v, f"{path}.{k}") for k, v in value.items()}
        if hint is dict:
            if not isinstance(value, dict):
                raise _CodecError(path, "object")
            return value
        if isinstance(hint, type):
            return self._convert_scalar(hint, value, path)
        raise _CodecError(path, str(hint))

    def _convert_scalar(self, hint: type, value: Any, path: str) -> Any:
        if issubclass(hint, Enum):
            try:
                return hint(value)
            except ValueError:
                raise _CodecError(path, f"one of {[m.value for m in hint]}") from None
        if hint is bool:
            if isinstance(value, bool):
                return value
            raise _CodecError(path, "bool")
        if hint is int:
            if isinstance(value, int) and not isinstance(value, bool):
                return value
            raise _CodecError(path, "int")
        if hint is str:
            if isinstance(value, str):
                return value
            raise _CodecError(path, "str")
        if hint is Decimal:
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                try:
                    return Decimal(value)
                except InvalidOperation:
                    raise _CodecError(path, "decimal string") from None
            raise _CodecError(path, "decimal string")
        if hint is datetime:
            if isinstance(value, str):
                try:
                    parsed = datetime.fromisoformat(value)
                except ValueError:
                    raise _CodecError(path, "ISO 8601 UTC timestamp") from None
                if parsed.tzinfo is None:
                    raise _CodecError(path, "ISO 8601 UTC timestamp")
                return parsed.astimezone(timezone.utc)
            raise _CodecError(path, "ISO 8601 UTC timestamp")
        if hint is date:
            if isinstance(value, str):
                try:
                    return date.fromisoformat(value)
                except ValueError:
                    raise _CodecError(path, "ISO date") from None
            raise _CodecError(path, "ISO date")
        if dataclasses.is_dataclass(hint):
            return self._build(hint, value, path)
        raise _CodecError(path, hint.__name__)

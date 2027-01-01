"""Small internal validators used by frozen dataclass __post_init__ methods."""

from __future__ import annotations

import math
import re

from src.contracts.errors import ErrorCode, ForgeError


def check_str(
    value: object,
    field: str,
    *,
    min_len: int = 0,
    max_len: int | None = None,
    pattern: str | None = None,
    non_blank: bool = False,
    code: ErrorCode = ErrorCode.SCHEMA_VALIDATION_FAILED,
) -> str:
    if not isinstance(value, str):
        raise ForgeError(code, f"Field '{field}' must be a string", details={"field": field})
    if len(value) < min_len:
        raise ForgeError(code, f"Field '{field}' is shorter than {min_len} characters", details={"field": field})
    if max_len is not None and len(value) > max_len:
        raise ForgeError(code, f"Field '{field}' exceeds {max_len} characters", details={"field": field})
    if non_blank and not value.strip():
        raise ForgeError(code, f"Field '{field}' must not be blank", details={"field": field})
    if pattern is not None and re.search(pattern, value) is None:
        raise ForgeError(code, f"Field '{field}' does not match required pattern", details={"field": field})
    return value


def check_int(
    value: object,
    field: str,
    *,
    min_value: int | None = None,
    max_value: int | None = None,
    code: ErrorCode = ErrorCode.SCHEMA_VALIDATION_FAILED,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ForgeError(code, f"Field '{field}' must be an integer", details={"field": field})
    if min_value is not None and value < min_value:
        raise ForgeError(code, f"Field '{field}' must be >= {min_value}", details={"field": field})
    if max_value is not None and value > max_value:
        raise ForgeError(code, f"Field '{field}' must be <= {max_value}", details={"field": field})
    return value


def check_number(
    value: object,
    field: str,
    *,
    min_value: float | None = None,
    max_value: float | None = None,
    code: ErrorCode = ErrorCode.SCHEMA_VALIDATION_FAILED,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ForgeError(code, f"Field '{field}' must be a finite number", details={"field": field})
    numeric = float(value)
    if min_value is not None and numeric < min_value:
        raise ForgeError(code, f"Field '{field}' must be >= {min_value}", details={"field": field})
    if max_value is not None and numeric > max_value:
        raise ForgeError(code, f"Field '{field}' must be <= {max_value}", details={"field": field})
    return numeric


def check_str_tuple(
    values: object,
    field: str,
    *,
    max_items: int,
    item_min_len: int = 1,
    item_max_len: int = 200,
) -> tuple[str, ...]:
    if not isinstance(values, tuple) or len(values) > max_items:
        raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, f"Field '{field}' must be a tuple of at most {max_items} strings")
    for item in values:
        check_str(item, field, min_len=item_min_len, max_len=item_max_len, non_blank=True)
    return values


def check_sha256(value: object, field: str) -> str:
    return check_str(value, field, min_len=64, max_len=64, pattern=r"^[0-9A-Fa-f]{64}$")

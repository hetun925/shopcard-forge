"""Stable error codes, structured exceptions, and CLI exit code mapping."""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping

EXIT_OK = 0
EXIT_INTERNAL_ERROR = 1
EXIT_INVALID_ARGUMENT = 2
EXIT_IO_ERROR = 3
EXIT_RENDER_ENV_ERROR = 4
EXIT_COMPLIANCE_GATE = 5
EXIT_PACKAGE_VALIDATION = 6
EXIT_NOT_IMPLEMENTED = 70


class ErrorCode(str, Enum):
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    INVALID_ARGUMENT = "INVALID_ARGUMENT"
    SCHEMA_VALIDATION_FAILED = "SCHEMA_VALIDATION_FAILED"
    UNKNOWN_PLATFORM = "UNKNOWN_PLATFORM"
    UNKNOWN_ASPECT_RATIO = "UNKNOWN_ASPECT_RATIO"
    INVALID_COLOR = "INVALID_COLOR"
    INVALID_SEED = "INVALID_SEED"
    INPUT_NOT_FOUND = "INPUT_NOT_FOUND"
    INVALID_PATH = "INVALID_PATH"
    IO_READ_FAILED = "IO_READ_FAILED"
    IO_WRITE_FAILED = "IO_WRITE_FAILED"
    ATOMIC_WRITE_FAILED = "ATOMIC_WRITE_FAILED"
    MANIFEST_INVALID = "MANIFEST_INVALID"
    RULE_PACK_INVALID = "RULE_PACK_INVALID"
    REPORT_SERIALIZATION_FAILED = "REPORT_SERIALIZATION_FAILED"
    FONT_NOT_FOUND = "FONT_NOT_FOUND"
    FONT_GLYPH_MISSING = "FONT_GLYPH_MISSING"
    RENDER_FAILED = "RENDER_FAILED"
    COMPLIANCE_GATE_FAILED = "COMPLIANCE_GATE_FAILED"
    PACKAGE_VALIDATION_FAILED = "PACKAGE_VALIDATION_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


EXIT_CODE_BY_ERROR: dict[ErrorCode, int] = {
    ErrorCode.NOT_IMPLEMENTED: EXIT_NOT_IMPLEMENTED,
    ErrorCode.INVALID_ARGUMENT: EXIT_INVALID_ARGUMENT,
    ErrorCode.SCHEMA_VALIDATION_FAILED: EXIT_INVALID_ARGUMENT,
    ErrorCode.UNKNOWN_PLATFORM: EXIT_INVALID_ARGUMENT,
    ErrorCode.UNKNOWN_ASPECT_RATIO: EXIT_INVALID_ARGUMENT,
    ErrorCode.INVALID_COLOR: EXIT_INVALID_ARGUMENT,
    ErrorCode.INVALID_SEED: EXIT_INVALID_ARGUMENT,
    ErrorCode.INPUT_NOT_FOUND: EXIT_IO_ERROR,
    ErrorCode.INVALID_PATH: EXIT_IO_ERROR,
    ErrorCode.IO_READ_FAILED: EXIT_IO_ERROR,
    ErrorCode.IO_WRITE_FAILED: EXIT_IO_ERROR,
    ErrorCode.ATOMIC_WRITE_FAILED: EXIT_IO_ERROR,
    ErrorCode.MANIFEST_INVALID: EXIT_IO_ERROR,
    ErrorCode.RULE_PACK_INVALID: EXIT_IO_ERROR,
    ErrorCode.REPORT_SERIALIZATION_FAILED: EXIT_IO_ERROR,
    ErrorCode.FONT_NOT_FOUND: EXIT_RENDER_ENV_ERROR,
    ErrorCode.FONT_GLYPH_MISSING: EXIT_RENDER_ENV_ERROR,
    ErrorCode.RENDER_FAILED: EXIT_RENDER_ENV_ERROR,
    ErrorCode.COMPLIANCE_GATE_FAILED: EXIT_COMPLIANCE_GATE,
    ErrorCode.PACKAGE_VALIDATION_FAILED: EXIT_PACKAGE_VALIDATION,
    ErrorCode.INTERNAL_ERROR: EXIT_INTERNAL_ERROR,
}


def exit_code_for(code: ErrorCode | str) -> int:
    """Return the stable process exit code for an ErrorCode or its string value."""
    try:
        enum_code = code if isinstance(code, ErrorCode) else ErrorCode(code)
    except ValueError:
        return EXIT_INTERNAL_ERROR
    return EXIT_CODE_BY_ERROR[enum_code]


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Enum):
        return _jsonable(value.value)
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return str(value)


class ForgeError(Exception):
    """Base error carrying a stable machine-readable ErrorCode."""

    def __init__(
        self,
        code: ErrorCode | str,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
        hint: str = "",
    ) -> None:
        self.code = code if isinstance(code, ErrorCode) else ErrorCode(code)
        self.message = str(message)
        self.details: dict[str, Any] = dict(details or {})
        self.hint = str(hint or "")
        super().__init__(self.message)

    @property
    def exit_code(self) -> int:
        return exit_code_for(self.code)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error": {
                "code": self.code.value,
                "message": self.message,
                "details": _jsonable(self.details),
                "hint": self.hint,
            },
        }

    def __str__(self) -> str:
        return f"{self.code.value}: {self.message}"


class NotImplementedFeatureError(ForgeError, NotImplementedError):
    """Raised by unimplemented features; satisfies both ForgeError and NotImplementedError."""

    def __init__(self, feature: str, hint: str = "") -> None:
        super().__init__(
            ErrorCode.NOT_IMPLEMENTED,
            f"NOT_IMPLEMENTED: {feature}",
            details={"feature": feature},
            hint=hint or "Contract is frozen on main; implement this entry point on its assigned feature branch.",
        )


def not_implemented(feature: str) -> NotImplementedFeatureError:
    """Build a NotImplementedFeatureError with code NOT_IMPLEMENTED."""
    return NotImplementedFeatureError(feature)

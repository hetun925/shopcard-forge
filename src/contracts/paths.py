"""Safe relative POSIX paths confined to an explicit root directory."""

from __future__ import annotations

import re
from pathlib import Path

from src.contracts.errors import ErrorCode, ForgeError

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def normalize_rel_posix(value: str) -> str:
    """Validate a canonical relative POSIX file path (no leading ./, .., drive, ADS)."""
    if not isinstance(value, str) or not value:
        raise ForgeError(ErrorCode.INVALID_PATH, "Relative path must be a non-empty string")
    if value != value.strip() or "\x00" in value:
        raise ForgeError(ErrorCode.INVALID_PATH, "Relative path contains NUL or leading/trailing whitespace")
    if "\\" in value:
        raise ForgeError(ErrorCode.INVALID_PATH, "Relative path must use forward slashes '/' only", details={"path": value[:120]})
    if value.startswith("/") or _WINDOWS_DRIVE_RE.match(value):
        raise ForgeError(ErrorCode.INVALID_PATH, "Absolute paths are not allowed in contracts", details={"path": value[:120]})
    if ":" in value:
        raise ForgeError(ErrorCode.INVALID_PATH, "Colons are not allowed in relative file paths (drive/ADS risk)")
    if len(value) > 1000:
        raise ForgeError(ErrorCode.INVALID_PATH, "Relative path exceeds maximum length")
    parts = value.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise ForgeError(ErrorCode.INVALID_PATH, f"Invalid path segment: {part!r}", details={"path": value[:120]})
        if len(part) > 200:
            raise ForgeError(ErrorCode.INVALID_PATH, "Path segment exceeds 200 characters")
        if part.endswith(".") or part.endswith(" "):
            raise ForgeError(ErrorCode.INVALID_PATH, "Path segment ends with dot or space (not portable on Windows)")
        stem = part.split(".")[0].upper()
        if stem in _WINDOWS_RESERVED:
            raise ForgeError(ErrorCode.INVALID_PATH, f"Reserved Windows device name in path: {part}")
    return value


def safe_join(root: Path, rel: str, *, must_exist: bool = False) -> Path:
    normalized = normalize_rel_posix(rel)
    root_resolved = Path(root).resolve()
    candidate = (root_resolved / Path(*normalized.split("/"))).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise ForgeError(
            ErrorCode.INVALID_PATH,
            "Resolved path escapes allowed root directory",
            details={"path": normalized},
        ) from exc
    if must_exist and not candidate.exists():
        raise ForgeError(
            ErrorCode.INPUT_NOT_FOUND,
            f"Required file not found at relative path '{normalized}'",
            details={"path": normalized},
        )
    return candidate


def to_posix_rel(path: Path, root: Path) -> str:
    resolved_path = Path(path).resolve()
    resolved_root = Path(root).resolve()
    try:
        rel = resolved_path.relative_to(resolved_root)
    except ValueError as exc:
        raise ForgeError(
            ErrorCode.INVALID_PATH,
            "Path is outside the supplied root; refusing absolute path in output",
            details={"filename": resolved_path.name},
        ) from exc
    return normalize_rel_posix(rel.as_posix())

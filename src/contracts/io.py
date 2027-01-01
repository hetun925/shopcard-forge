"""Canonical JSON serialization, hashing, and atomic file writes."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.serialization import to_plain

_RETRY_DELAYS_SECONDS = (0.05, 0.1, 0.2)


def canonical_json_text(obj: Any) -> str:
    text = json.dumps(to_plain(obj), ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    return text.replace("\r\n", "\n").replace("\r", "\n") + "\n"


def canonical_json_bytes(obj: Any) -> bytes:
    return canonical_json_text(obj).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(65536)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError as exc:
        raise ForgeError(
            ErrorCode.IO_READ_FAILED,
            f"Unable to read file for hashing: {exc.strerror or 'I/O error'}",
            details={"filename": Path(path).name},
        ) from exc
    return digest.hexdigest()


def atomic_write_bytes(target: Path, data: bytes) -> Path:
    """Write bytes to a sibling temporary file, fsync, and os.replace onto target."""
    target_path = Path(target)
    tmp_name: str | None = None
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=str(target_path.parent),
            prefix=f".{target_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_name = handle.name
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        last_error: OSError | None = None
        delays = (0.0,) + _RETRY_DELAYS_SECONDS
        for delay in delays:
            if delay:
                time.sleep(delay)
            try:
                os.replace(tmp_name, target_path)
                return target_path
            except PermissionError as exc:
                last_error = exc
                continue
            except OSError as exc:
                last_error = exc
                break
        raise ForgeError(
            ErrorCode.ATOMIC_WRITE_FAILED,
            f"Atomic replace failed for '{target_path.name}'",
            details={"target": target_path.name, "reason": str(last_error or "unknown")},
            hint="Close programs locking the output file and retry.",
        )
    except ForgeError:
        raise
    except OSError as exc:
        raise ForgeError(
            ErrorCode.ATOMIC_WRITE_FAILED,
            f"Atomic write failed for '{target_path.name}'",
            details={"target": target_path.name, "reason": exc.strerror or type(exc).__name__},
        ) from exc
    finally:
        if tmp_name is not None and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def atomic_write_text(target: Path, text: str) -> Path:
    normalized = str(text).replace("\r\n", "\n").replace("\r", "\n")
    return atomic_write_bytes(target, normalized.encode("utf-8"))


def write_json_atomic(target: Path, obj: Any) -> Path:
    try:
        payload = canonical_json_bytes(obj)
    except (TypeError, ValueError) as exc:
        raise ForgeError(
            ErrorCode.REPORT_SERIALIZATION_FAILED,
            f"Object cannot be serialized as canonical JSON: {exc}",
            details={"target": Path(target).name},
        ) from exc
    return atomic_write_bytes(target, payload)


def read_json(path: Path) -> Any:
    source = Path(path)
    if not source.is_file():
        raise ForgeError(
            ErrorCode.INPUT_NOT_FOUND,
            f"JSON input file not found: '{source.name}'",
            details={"filename": source.name},
        )
    try:
        raw = source.read_bytes()
    except OSError as exc:
        raise ForgeError(
            ErrorCode.IO_READ_FAILED,
            f"Failed reading JSON file '{source.name}'",
            details={"filename": source.name},
        ) from exc
    try:
        text = raw.decode("utf-8-sig")
        return json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ForgeError(
            ErrorCode.SCHEMA_VALIDATION_FAILED,
            f"Invalid UTF-8 JSON in '{source.name}': {exc}",
            details={"filename": source.name},
        ) from exc

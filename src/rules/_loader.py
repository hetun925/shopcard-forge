"""Hot-pluggable rule pack loader with deep-merge overrides and error wrapping."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping as MappingABC
from pathlib import Path
from typing import Any, Mapping

from src.contracts import BUILTIN_PLATFORMS, ErrorCode, ForgeError, RulePack

from src.rules._platforms import normalize_platform

BUILTIN_PACKS_DIR: Path = Path(__file__).resolve().parent / "packs"


def _is_real_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"Non-finite JSON constant not allowed: {value}")


def _deep_merge(base: Any, override: Any) -> Any:
    """Recursively merge mappings; replace lists and scalars wholesale."""
    if isinstance(base, dict) and isinstance(override, MappingABC):
        merged: dict[Any, Any] = dict(base)
        for key, value in override.items():
            if key in merged and isinstance(merged[key], dict) and isinstance(value, MappingABC):
                merged[key] = _deep_merge(merged[key], value)
            else:
                merged[key] = copy.deepcopy(value)
        return merged
    return copy.deepcopy(override)


def _read_json(path: Path) -> Any:
    filename = path.name
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ForgeError(
            ErrorCode.RULE_PACK_INVALID,
            f"Unable to read rule pack file '{filename}'",
            details={"filename": filename, "reason": exc.strerror or type(exc).__name__},
        ) from exc
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ForgeError(
            ErrorCode.RULE_PACK_INVALID,
            f"Rule pack '{filename}' is not valid UTF-8",
            details={"filename": filename, "reason": "invalid_utf8"},
        ) from exc
    try:
        return json.loads(text, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        raise ForgeError(
            ErrorCode.RULE_PACK_INVALID,
            f"Malformed JSON in rule pack '{filename}': {exc.msg}",
            details={"filename": filename, "line": exc.lineno, "column": exc.colno},
        ) from exc
    except ValueError as exc:
        raise ForgeError(
            ErrorCode.RULE_PACK_INVALID,
            f"Invalid JSON value in rule pack '{filename}'",
            details={"filename": filename, "reason": "invalid_json_constant"},
        ) from exc


def _validate_pack_data(data: Any, filename: str) -> RulePack:
    if not isinstance(data, dict):
        raise ForgeError(
            ErrorCode.RULE_PACK_INVALID,
            f"Rule pack '{filename}' must be a JSON object",
            details={"filename": filename},
        )
    pack = RulePack.from_dict(data, validate=True)
    seen: set[str] = set()
    duplicates: set[str] = set()
    for rule in pack.banned_terms:
        if rule.term in seen:
            duplicates.add(rule.term)
        seen.add(rule.term)
    if duplicates:
        ordered = sorted(duplicates)
        raise ForgeError(
            ErrorCode.RULE_PACK_INVALID,
            f"Rule pack '{filename}' contains duplicate terms: {', '.join(ordered[:10])}",
            details={"filename": filename, "duplicate_terms": ordered[:20]},
        )
    return pack


def _safe_error_details(exc: ForgeError, filename: str) -> dict[str, Any]:
    details: dict[str, Any] = {"filename": filename}
    raw_details = exc.details if isinstance(exc.details, dict) else {}
    issues = raw_details.get("issues")
    if isinstance(issues, list):
        details["issues"] = issues[:20]
    if "field" in raw_details:
        details["field"] = str(raw_details["field"])
    unknown = raw_details.get("unknown_fields")
    if isinstance(unknown, list):
        details["unknown_fields"] = [str(item) for item in unknown[:10]]
    return details


def load_rule_pack(
    platform: str,
    *,
    pack_dir: Path | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> RulePack:
    """Resolve platform, load external or builtin JSON, apply overrides, validate."""
    resolved_id = normalize_platform(platform)

    external_dir: Path | None = None
    if pack_dir is not None:
        try:
            external_dir = Path(pack_dir)
        except (TypeError, ValueError) as exc:
            raise ForgeError(
                ErrorCode.INVALID_ARGUMENT,
                "pack_dir must be a filesystem path or None",
            ) from exc

    external_path: Path | None = None
    if external_dir is not None:
        candidate = external_dir / f"{resolved_id}.json"
        if _is_real_file(candidate):
            external_path = candidate

    is_builtin = resolved_id in BUILTIN_PLATFORMS
    if external_path is not None:
        source_path = external_path
    elif is_builtin:
        source_path = BUILTIN_PACKS_DIR / f"{resolved_id}.json"
    else:
        raise ForgeError(
            ErrorCode.UNKNOWN_PLATFORM,
            f"Custom platform '{resolved_id}' requires an existing '{resolved_id}.json' in pack_dir",
            details={"platform": resolved_id},
        )

    filename = source_path.name
    try:
        raw_data = _read_json(source_path)
        if not isinstance(raw_data, dict):
            raise ForgeError(
                ErrorCode.RULE_PACK_INVALID,
                f"Rule pack '{filename}' must contain a JSON object",
                details={"filename": filename},
            )
        if raw_data.get("platform_id") != resolved_id:
            raise ForgeError(
                ErrorCode.RULE_PACK_INVALID,
                f"Rule pack '{filename}' platform_id differs from requested '{resolved_id}'",
                details={"filename": filename, "expected_platform_id": resolved_id},
            )
        base_pack = _validate_pack_data(raw_data, filename)

        merged: dict[str, Any] = base_pack.to_dict()
        if overrides is not None:
            if not isinstance(overrides, MappingABC):
                raise ForgeError(
                    ErrorCode.RULE_PACK_INVALID,
                    "overrides must be a mapping or None",
                    details={"filename": filename},
                )
            merged_value = _deep_merge(merged, overrides)
            if not isinstance(merged_value, dict):
                raise ForgeError(
                    ErrorCode.RULE_PACK_INVALID,
                    "Merged rule pack must remain a mapping",
                    details={"filename": filename},
                )
            merged = merged_value
        merged["platform_id"] = resolved_id
        return _validate_pack_data(merged, filename)
    except ForgeError as exc:
        if exc.code is ErrorCode.RULE_PACK_INVALID:
            raise
        raise ForgeError(
            ErrorCode.RULE_PACK_INVALID,
            f"Invalid rule pack '{filename}': {exc.message}",
            details=_safe_error_details(exc, filename),
        ) from exc
    except Exception as exc:
        raise ForgeError(
            ErrorCode.RULE_PACK_INVALID,
            f"Invalid rule pack '{filename}' ({type(exc).__name__})",
            details={"filename": filename, "error_type": type(exc).__name__},
        ) from exc

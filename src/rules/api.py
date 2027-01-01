"""Frozen public API for platform rules. Owned by feat/platform-rules."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from src.contracts import BUILTIN_PLATFORMS, RulePack
from src.rules._loader import load_rule_pack as _load_rule_pack
from src.rules._platforms import normalize_platform as _normalize_platform


def normalize_platform(value: str) -> str:
    """Return canonical builtin platform_id or validated custom slug; raise UNKNOWN_PLATFORM on failure."""
    return _normalize_platform(value)


def list_platforms() -> tuple[str, ...]:
    """Return builtin platform IDs in canonical PlatformId declaration order."""
    return BUILTIN_PLATFORMS


def load_rule_pack(
    platform: str,
    *,
    pack_dir: Path | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> RulePack:
    """Load hot-pluggable JSON pack from pack_dir (fallback builtin), apply overrides, validate."""
    return _load_rule_pack(platform, pack_dir=pack_dir, overrides=overrides)

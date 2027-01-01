"""Frozen public API for platform rules. Owned by feat/platform-rules."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from src.contracts import RulePack, not_implemented


def normalize_platform(value: str) -> str:
    """Return canonical builtin platform_id or validated custom slug; raise UNKNOWN_PLATFORM on failure."""
    raise not_implemented("rules.normalize_platform")


def list_platforms() -> tuple[str, ...]:
    """Return builtin platform IDs in canonical PlatformId declaration order."""
    raise not_implemented("rules.list_platforms")


def load_rule_pack(
    platform: str,
    *,
    pack_dir: Path | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> RulePack:
    """Load hot-pluggable JSON pack from pack_dir (fallback builtin), apply overrides, validate."""
    raise not_implemented("rules.load_rule_pack")

"""Platform alias normalization and custom slug validation (pure functions)."""

from __future__ import annotations

import re
from typing import Final

from src.contracts import BUILTIN_PLATFORMS, ErrorCode, ForgeError
from src.contracts.rules import PLATFORM_ID_PATTERN

_ALIAS_GROUPS: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    ("generic", ("generic", "default", "通用", "通用基线")),
    ("pinduoduo", ("pinduoduo", "pdd", "拼多多")),
    ("taobao_tmall", ("taobao_tmall", "taobao", "tmall", "淘宝", "天猫", "淘宝/天猫", "淘宝天猫")),
    ("douyin_shop", ("douyin_shop", "douyin", "抖店", "抖音", "抖音小店")),
    ("xiaohongshu", ("xiaohongshu", "xhs", "小红书")),
    (
        "shopify_amazon_en",
        ("shopify_amazon_en", "shopify", "amazon", "英文站", "shopify/amazon"),
    ),
)

ALIASES: Final[dict[str, str]] = {
    alias.strip().lower(): canonical
    for canonical, aliases in _ALIAS_GROUPS
    for alias in aliases
}
for _builtin_id in BUILTIN_PLATFORMS:
    ALIASES.setdefault(_builtin_id, _builtin_id)

_SLUG_BODY = PLATFORM_ID_PATTERN.strip("^$")
_SLUG_RE = re.compile(_SLUG_BODY)


def normalize_platform(value: str) -> str:
    """Return canonical builtin platform_id or validated lowercase custom slug."""
    if not isinstance(value, str):
        raise ForgeError(
            ErrorCode.UNKNOWN_PLATFORM,
            "Platform identifier must be a string",
            details={"input_type": type(value).__name__},
        )
    stripped = value.strip()
    if not stripped or "\x00" in stripped:
        raise ForgeError(
            ErrorCode.UNKNOWN_PLATFORM,
            "Platform identifier must not be empty or contain NUL characters",
        )
    lowered = stripped.lower()
    alias_hit = ALIASES.get(lowered)
    if alias_hit is not None:
        return alias_hit
    if _SLUG_RE.fullmatch(lowered) is not None:
        return lowered
    raise ForgeError(
        ErrorCode.UNKNOWN_PLATFORM,
        f"Unknown or invalid platform identifier: '{lowered[:64]}'",
        details={"platform": lowered[:64]},
    )

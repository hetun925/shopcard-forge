"""WCAG 2.x relative luminance, contrast ratio, and hex color helpers."""

from __future__ import annotations

import re

from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.geometry import round_half_up

WCAG_NORMAL_TEXT = 4.5
WCAG_LARGE_TEXT = 3.0
HEX_COLOR_PATTERN = r"^#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})$"
_HEX_RE = re.compile(HEX_COLOR_PATTERN)


def normalize_hex(value: str) -> str:
    if not isinstance(value, str):
        raise ForgeError(ErrorCode.INVALID_COLOR, "Hex color must be a string", details={"value_type": type(value).__name__})
    candidate = value.strip()
    if not _HEX_RE.match(candidate):
        raise ForgeError(
            ErrorCode.INVALID_COLOR,
            "Hex color must be #RRGGBB or #RGB (opaque colors only)",
            details={"value": candidate[:32]},
        )
    body = candidate[1:]
    if len(body) == 3:
        body = "".join(ch * 2 for ch in body)
    return "#" + body.upper()


def parse_hex(value: str) -> tuple[int, int, int]:
    canonical = normalize_hex(value)
    return int(canonical[1:3], 16), int(canonical[3:5], 16), int(canonical[5:7], 16)


def _linear_channel(channel: float) -> float:
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    r, g, b = (channel / 255.0 for channel in parse_hex(hex_color))
    return 0.2126 * _linear_channel(r) + 0.7152 * _linear_channel(g) + 0.0722 * _linear_channel(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def is_large_text(font_size_px: int, bold: bool, scale: float = 1.0) -> bool:
    """WCAG large text: >=24 CSS px regular or >=18.66 CSS px bold, scaled to canvas."""
    regular_min = round_half_up(24.0 * scale)
    bold_min = round_half_up(18.66 * scale)
    return font_size_px >= (bold_min if bold else regular_min)


def meets_wcag(fg_hex: str, bg_hex: str, *, is_large: bool = False) -> bool:
    threshold = WCAG_LARGE_TEXT if is_large else WCAG_NORMAL_TEXT
    # Compare unrounded ratio so 4.498 does not pass after rounding to 4.50.
    return contrast_ratio(fg_hex, bg_hex) >= threshold

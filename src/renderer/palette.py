"""Deterministic color mixing and WCAG-safe foreground/backdrop selection."""

from __future__ import annotations

from src.contracts.color import contrast_ratio as _wcag_ratio
from src.contracts.color import normalize_hex, parse_hex
from src.contracts.geometry import round_half_up

CANVAS_BG = "#F3EFE7"
SURFACE = "#FFFFFF"
SURFACE_SOFT = "#F5F2EC"
KEY_CELL_BG = "#ECE8DF"
INK = "#182633"
INK_MUTED = "#384A59"
BORDER = "#E1DBD0"
DEEP_PANEL = "#1E2F3D"
DEEP_PANEL_FG = "#FFFFFF"


def mix(hex_a: str, hex_b: str, t: float) -> str:
    factor = max(0.0, min(1.0, float(t)))
    r1, g1, b1 = parse_hex(hex_a)
    r2, g2, b2 = parse_hex(hex_b)
    r = round_half_up(r1 + (r2 - r1) * factor)
    g = round_half_up(g1 + (g2 - g1) * factor)
    b = round_half_up(b1 + (b2 - b1) * factor)
    return normalize_hex(f"#{r:02X}{g:02X}{b:02X}")


def tint(hex_color: str, amount: float, base: str = SURFACE) -> str:
    return mix(base, hex_color, amount)


def best_fg_on(bg_hex: str, dark: str = "#121E29", light: str = "#FFFFFF") -> str:
    r_dark = _wcag_ratio(dark, bg_hex)
    r_light = _wcag_ratio(light, bg_hex)
    return dark if r_dark >= r_light else light


def safe_pill(bg_candidate: str, *, min_ratio: float = 4.8) -> tuple[str, str]:
    """Return (bg_hex, fg_hex) guaranteed to meet normal-text WCAG contrast when possible."""
    bg = normalize_hex(bg_candidate)
    dark_fg = "#121E29"
    if _wcag_ratio("#FFFFFF", bg) >= min_ratio:
        return bg, "#FFFFFF"
    if _wcag_ratio(dark_fg, bg) >= min_ratio:
        return bg, dark_fg
    for step in range(1, 21):
        candidate = mix(bg, "#101A24", step * 0.05)
        if _wcag_ratio("#FFFFFF", candidate) >= min_ratio:
            return candidate, "#FFFFFF"
    return DEEP_PANEL, DEEP_PANEL_FG

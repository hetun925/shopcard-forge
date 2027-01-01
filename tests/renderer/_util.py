"""Shared helpers for renderer unit tests (no sibling branch imports)."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import ImageFont

from src.renderer import fonts

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_xss_payloads() -> list[str]:
    fixture = REPO_ROOT / "tests" / "fixtures" / "xss_payloads.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    return list(data["payloads"])


def default_env_has_cjk_font() -> bool:
    source = fonts.resolve_font_source(None)
    if source is None:
        return False
    font = fonts.resolve_font(32, font_path=source)
    return not fonts.missing_glyphs(font, "双层隔热随行杯雾蓝")


def fake_ascii_font(size: int, font_path=None):
    pixel = max(1, int(size))
    try:
        return ImageFont.load_default(size=pixel)
    except TypeError:
        return ImageFont.load_default()


def image_color_set(img, *, limit: int = 10_000_000) -> set[tuple[int, int, int]]:
    rgb = img.convert("RGB")
    found = rgb.getcolors(maxcolors=limit)
    if found is None:
        return set()
    return {color for _count, color in found}

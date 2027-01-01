"""Lossless CJK/Latin token wrapping, kinsoku rules, shrink-to-fit and WCAG text layout."""

from __future__ import annotations

import math
import re
from pathlib import Path

from PIL import Image, ImageDraw

from src.contracts import (
    ErrorCode,
    FitStatus,
    ForgeError,
    Rect,
    TextAlign,
    TextBoxLayout,
    TextStyle,
    round_half_up,
)
from src.contracts.color import contrast_ratio as _wcag_ratio
from src.contracts.color import is_large_text as _is_large_text
from src.contracts.color import meets_wcag as _meets_wcag
from src.contracts.color import normalize_hex
from src.renderer import fonts, palette
from src.renderer.canvas import CardCanvas

LINE_START_FORBIDDEN = "，。！？、；：）】》”’"
LINE_END_FORBIDDEN = "（【《“‘"

_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[.'%][A-Za-z0-9]+)*%?")


def default_ascii_fallback(text: str) -> str:
    mapped = "".join(ch if 32 <= ord(ch) < 127 else " " for ch in str(text))
    collapsed = " ".join(mapped.split())
    if collapsed.strip():
        return collapsed.strip()[:96]
    return "ASCII TEXT"


def _is_ascii_alnum(ch: str) -> bool:
    return ch.isascii() and ch.isalnum()


def _tokenize(text: str) -> list[tuple[str, str]]:
    normalized = str(text).replace("\r\n", "\n").replace("\r", "\n")
    tokens: list[tuple[str, str]] = []
    i = 0
    n = len(normalized)
    while i < n:
        ch = normalized[i]
        if ch == "\n":
            tokens.append(("newline", "\n"))
            i += 1
        elif ch.isspace():
            j = i + 1
            while j < n and normalized[j].isspace() and normalized[j] != "\n":
                j += 1
            tokens.append(("space", normalized[i:j]))
            i = j
        elif _is_ascii_alnum(ch):
            match = _WORD_RE.match(normalized, i)
            if match is not None:
                tokens.append(("word", match.group(0)))
                i = match.end()
            else:
                tokens.append(("word", ch))
                i += 1
        else:
            tokens.append(("char", ch))
            i += 1
    return tokens


def _hard_chunks(word: str, font, box_width: int) -> list[str]:
    chunks: list[str] = []
    piece = ""
    for ch in word:
        candidate = piece + ch
        if piece and font.getlength(candidate) > box_width:
            chunks.append(piece)
            piece = ch
        else:
            piece = candidate
    if piece:
        chunks.append(piece)
    return chunks or [word]


def _has_nonspace_parts(items: list[str]) -> bool:
    return any(part.strip() for part in items)


def _wrap_lines(text: str, font, box_width: int) -> list[str]:
    width_limit = max(0, int(box_width))
    tokens = _tokenize(text)
    expanded: list[tuple[str, str]] = []
    for kind, val in tokens:
        if kind == "word" and width_limit > 0 and font.getlength(val) > width_limit:
            for chunk in _hard_chunks(val, font, width_limit):
                expanded.append(("chunk", chunk))
        else:
            expanded.append((kind, val))

    lines: list[str] = []
    cur: list[str] = []

    def flush() -> None:
        nonlocal cur
        line_str = "".join(cur).strip()
        if line_str:
            lines.append(line_str)
        cur = []

    for kind, val in expanded:
        if kind == "newline":
            flush()
            continue
        if kind == "space":
            if cur and _has_nonspace_parts(cur):
                cur.append(val)
            continue

        cur_str = "".join(cur).strip()
        if not cur_str:
            cur = [val]
            continue

        if kind == "char" and val in LINE_START_FORBIDDEN:
            cur.append(val)
            continue

        candidate = "".join(cur) + val
        if font.getlength(candidate) <= width_limit:
            cur.append(val)
            continue

        carry: list[str] = []
        while cur and not cur[-1].strip():
            cur.pop()
        while (
            len(cur) >= 2
            and len(cur[-1]) == 1
            and cur[-1] in LINE_END_FORBIDDEN
            and _has_nonspace_parts(cur[:-1])
        ):
            carry.insert(0, cur.pop())
        flush()
        cur = carry + [val]

    flush()
    if not lines:
        lines = [" "]
    return lines


class TextEngine:
    """Per-render measurement context sharing resolved font source and PIL draw handle."""

    def __init__(self, *, font_path: Path | None, strict_fonts: bool) -> None:
        self.source_path = fonts.resolve_font_source(font_path)
        self.strict_fonts = bool(strict_fonts)
        self._img = Image.new("RGB", (8, 8), "#FFFFFF")
        self.draw = ImageDraw.Draw(self._img)

    def load_font(self, size: int):
        return fonts.resolve_font(size, font_path=self.source_path)


def _line_positions_and_ink(
    engine: TextEngine,
    lines: list[str],
    font,
    box: Rect,
    line_height_px: int,
    align: TextAlign,
) -> tuple[list[tuple[int, int, str]], Rect]:
    positions: list[tuple[int, int, str]] = []
    boxes: list[tuple[int, int, int, int]] = []
    for idx, line in enumerate(lines):
        line_w = font.getlength(line)
        if align is TextAlign.CENTER:
            x = box.x + int(math.floor((box.width - line_w) / 2.0))
        elif align is TextAlign.RIGHT:
            x = box.right - round_half_up(line_w)
        else:
            x = box.x
        y = box.y + idx * line_height_px
        positions.append((x, y, line))
        bbox = engine.draw.textbbox((x, y), line, font=font)
        boxes.append((int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])))

    if not boxes:
        return positions, Rect(box.x, box.y, 0, 0)
    ux0 = min(b[0] for b in boxes)
    uy0 = min(b[1] for b in boxes)
    ux1 = max(b[2] for b in boxes)
    uy1 = max(b[3] for b in boxes)
    ink = Rect(x=ux0, y=uy0, width=max(0, ux1 - ux0), height=max(0, uy1 - uy0))
    return positions, ink


def compute_text_layout(
    engine: TextEngine,
    text: str,
    *,
    box_width: int,
    box_height: int,
    style: TextStyle,
    element_id: str,
    role: str,
    box_x: int = 0,
    box_y: int = 0,
    bg_hex: str | None = None,
    safe_area: Rect | None = None,
    fallback_text: str | None = None,
) -> tuple[TextBoxLayout, list[str], list[tuple[int, int, str]], object]:
    """Core layout returning (TextBoxLayout, warnings, draw positions, font)."""
    bw = max(0, int(box_width))
    bh = max(0, int(box_height))
    box = Rect(x=int(box_x), y=int(box_y), width=bw, height=bh)
    effective_bg = normalize_hex(style.background_hex) if style.background_hex is not None else normalize_hex(
        bg_hex or palette.SURFACE
    )
    warnings: list[str] = []
    original_text = str(text)

    probe_font = engine.load_font(style.font_size_px)
    missing = fonts.missing_glyphs(probe_font, original_text)
    if missing:
        if engine.strict_fonts:
            raise ForgeError(
                ErrorCode.FONT_GLYPH_MISSING,
                "Selected font lacks required glyphs for text",
                details={
                    "role": role[:40] or "text",
                    "missing_count": len(missing),
                    "sample_codepoints": [f"U+{ord(ch):04X}" for ch in missing[:8]],
                },
                hint="Install a CJK font such as Noto Sans CJK SC or pass --font with full glyph coverage.",
            )
        candidate_fallback = fallback_text if fallback_text is not None else default_ascii_fallback(original_text)
        actual_text = candidate_fallback if candidate_fallback.strip() else "ASCII TEXT"
        if fonts.missing_glyphs(probe_font, actual_text):
            actual_text = "TEXT"
        warnings.append("FONT_FALLBACK_ASCII")
    else:
        actual_text = original_text

    def attempt(size: int):
        font = engine.load_font(size)
        lines = _wrap_lines(actual_text, font, bw)
        line_height_px = max(1, min(2000, round_half_up(size * style.line_height_ratio)))
        max_line_w = max((font.getlength(line) for line in lines), default=0.0)
        ok = (
            len(lines) <= style.max_lines
            and max_line_w <= bw
            and (len(lines) * line_height_px) <= bh
        )
        return ok, lines, font, line_height_px, max_line_w

    lo = int(style.min_font_size_px)
    hi = int(style.font_size_px)
    best_size: int | None = None
    lo_cursor, hi_cursor = lo, hi
    while lo_cursor <= hi_cursor:
        mid = (lo_cursor + hi_cursor) // 2
        ok, _lines, _font, _lh, _mw = attempt(mid)
        if ok:
            best_size = mid
            lo_cursor = mid + 1
        else:
            hi_cursor = mid - 1

    if best_size is not None:
        size = best_size
        _ok, lines, font, line_height_px, max_line_w = attempt(size)
        positions, ink_box = _line_positions_and_ink(engine, lines, font, box, line_height_px, style.align)
        if safe_area is not None:
            while not ink_box.is_inside(safe_area) and size > style.min_font_size_px:
                size -= 1
                _ok, lines, font, line_height_px, max_line_w = attempt(size)
                positions, ink_box = _line_positions_and_ink(
                    engine, lines, font, box, line_height_px, style.align
                )
        overflow_px = 0
        if size < style.font_size_px:
            fit_status = FitStatus.SHRUNK
        elif len(lines) > 1:
            fit_status = FitStatus.WRAPPED
        else:
            fit_status = FitStatus.EXACT
    else:
        size = int(style.min_font_size_px)
        _ok, lines, font, line_height_px, max_line_w = attempt(size)
        positions, ink_box = _line_positions_and_ink(engine, lines, font, box, line_height_px, style.align)
        w_excess = max(0, math.ceil(max_line_w - bw))
        h_excess = max(0, len(lines) * line_height_px - bh)
        lines_excess = max(0, (len(lines) - style.max_lines) * line_height_px) if len(lines) > style.max_lines else 0
        ink_w_excess = max(0, box.x - ink_box.x, ink_box.right - box.right)
        ink_h_excess = max(0, box.y - ink_box.y, ink_box.bottom - box.bottom)
        overflow_px = max(1, w_excess, h_excess, lines_excess, ink_w_excess, ink_h_excess)
        fit_status = FitStatus.OVERFLOW
        warnings.append("TEXT_OVERFLOW")

    fg_hex = normalize_hex(style.color_hex)
    ratio_val = float(round(_wcag_ratio(fg_hex, effective_bg), 4))
    ratio_val = max(1.0, min(21.0, ratio_val))
    large = _is_large_text(size, style.bold, 1.0)
    wcag_ok = _meets_wcag(fg_hex, effective_bg, is_large=large)
    if safe_area is None:
        within_safe = (
            ink_box.x >= 0
            and ink_box.y >= 0
            and ink_box.right <= int(box_width)
            and ink_box.bottom <= int(box_height)
        )
    else:
        within_safe = ink_box.is_inside(safe_area)

    layout = TextBoxLayout(
        element_id=element_id,
        role=role,
        text=actual_text,
        lines=tuple(lines),
        box=box,
        ink_box=ink_box,
        font_size_px=int(size),
        line_height_px=int(line_height_px),
        fit_status=fit_status,
        overflow_px=int(overflow_px),
        fg_hex=fg_hex,
        bg_hex=effective_bg,
        contrast_ratio=ratio_val,
        is_large_text=large,
        wcag_pass=wcag_ok,
        within_safe_area=within_safe,
    )
    return layout, warnings, positions, font


def draw_card_text(
    canvas: CardCanvas,
    engine: TextEngine,
    *,
    box: Rect,
    text: str,
    style: TextStyle,
    element_id: str,
    role: str,
    bg_hex: str,
    safe_area: Rect,
    fallback_text: str | None = None,
    backdrop: bool = True,
    pad_x: int = 0,
    pad_y: int = 0,
    radius: int = 0,
) -> tuple[TextBoxLayout, list[str]]:
    tb, warns, positions, font = compute_text_layout(
        engine,
        text,
        box_width=box.width,
        box_height=box.height,
        style=style,
        element_id=element_id,
        role=role,
        box_x=box.x,
        box_y=box.y,
        bg_hex=bg_hex,
        safe_area=safe_area,
        fallback_text=fallback_text,
    )
    if backdrop:
        x0 = min(tb.box.x, tb.ink_box.x) - max(0, int(pad_x))
        y0 = min(tb.box.y, tb.ink_box.y) - max(0, int(pad_y))
        x1 = max(tb.box.right, tb.ink_box.right) + max(0, int(pad_x))
        y1 = max(tb.box.bottom, tb.ink_box.bottom) + max(0, int(pad_y))
        canvas.rect(x0, y0, max(1, x1 - x0), max(1, y1 - y0), tb.bg_hex, rx=max(0, int(radius)))
    for x, y, line in positions:
        canvas.text_line(
            line,
            x=x,
            y=y,
            font=font,
            fill_hex=tb.fg_hex,
            size_px=tb.font_size_px,
            bold=style.bold,
        )
    return tb, warns

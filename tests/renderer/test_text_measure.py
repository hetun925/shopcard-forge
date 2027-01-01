from __future__ import annotations

import os
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from src.contracts import (
    ErrorCode,
    FitStatus,
    ForgeError,
    TextAlign,
    TextStyle,
    normalize_layout_text,
)
from src.contracts.color import contrast_ratio as wcag_ratio
from src.contracts.color import is_large_text, meets_wcag
from src.renderer.api import measure_and_wrap_text
from src.renderer.text import LINE_END_FORBIDDEN, LINE_START_FORBIDDEN

from tests.renderer._util import fake_ascii_font
from unittest import mock


@contextmanager
def _chdir(path: Path):
    prev = Path.cwd()
    os.chdir(str(path))
    try:
        yield
    finally:
        os.chdir(str(prev))


class MeasureAndWrapTextTests(unittest.TestCase):
    def test_long_chinese_and_long_unbroken_english_lossless_no_exception(self) -> None:
        zh_text = ("双层隔热随行杯便携轻巧防漏耐用大容量" * 10)[:100]
        self.assertEqual(len(zh_text), 100)
        style_zh = TextStyle(
            font_size_px=32,
            min_font_size_px=10,
            color_hex="#182633",
            max_lines=12,
            background_hex="#FFFFFF",
            line_height_ratio=1.3,
        )
        lb_zh = measure_and_wrap_text(zh_text, box_width=150, box_height=420, style=style_zh)
        self.assertEqual(lb_zh.element_id, "measure")
        self.assertEqual(lb_zh.role, "text")
        self.assertEqual(normalize_layout_text("".join(lb_zh.lines)), normalize_layout_text(zh_text))
        self.assertTrue(lb_zh.lines)
        self.assertFalse(hasattr(lb_zh, "warnings"))

        en_text = ("SupercalifragilisticExpialidocious0123456789ABCDEFGHIJ")[:80].ljust(80, "x")
        self.assertEqual(len(en_text), 80)
        self.assertNotIn(" ", en_text)
        style_en = TextStyle(
            font_size_px=28,
            min_font_size_px=10,
            color_hex="#182633",
            max_lines=16,
            background_hex="#FFFFFF",
            line_height_ratio=1.25,
        )
        lb_en = measure_and_wrap_text(en_text, box_width=110, box_height=520, style=style_en)
        self.assertEqual(normalize_layout_text("".join(lb_en.lines)), normalize_layout_text(en_text))
        self.assertGreater(len(lb_en.lines), 1)
        for line in lb_en.lines:
            self.assertNotIn("…", line)
            self.assertNotIn("...", line)

    def test_overflow_true_and_false_fit_cases(self) -> None:
        style_tight = TextStyle(
            font_size_px=40,
            min_font_size_px=28,
            color_hex="#182633",
            max_lines=2,
            background_hex="#FFFFFF",
            line_height_ratio=1.25,
        )
        long_zh = "便携水杯双层锁温结构轻盈耐用" * 5
        ov = measure_and_wrap_text(long_zh, box_width=120, box_height=70, style=style_tight)
        self.assertEqual(ov.fit_status, FitStatus.OVERFLOW)
        self.assertGreater(ov.overflow_px, 0)
        self.assertIsInstance(ov.overflow_px, int)
        self.assertEqual(normalize_layout_text("".join(ov.lines)), normalize_layout_text(long_zh))
        self.assertFalse(ov.within_safe_area)
        for line in ov.lines:
            self.assertNotIn("…", line)

        short = measure_and_wrap_text("隔热杯", box_width=500, box_height=200, style=style_tight)
        self.assertEqual(short.fit_status, FitStatus.EXACT)
        self.assertEqual(short.overflow_px, 0)
        self.assertEqual(short.font_size_px, 40)
        self.assertTrue(short.within_safe_area)
        self.assertTrue(short.wcag_pass)
        self.assertTrue(short.is_large_text)

        # Force shrink-to-fit (fits after shrinking, not overflow).
        style_shrink = TextStyle(
            font_size_px=60,
            min_font_size_px=10,
            color_hex="#FFFFFF",
            max_lines=2,
            background_hex="#1E2F3D",
            line_height_ratio=1.25,
        )
        shrunk = measure_and_wrap_text("双层隔热便携水杯", box_width=180, box_height=120, style=style_shrink)
        self.assertEqual(shrunk.overflow_px, 0)
        self.assertIn(shrunk.fit_status, (FitStatus.SHRUNK, FitStatus.WRAPPED))
        self.assertLess(shrunk.font_size_px, 60)

        # Lines count constraint (max_lines) must also trigger OVERFLOW at min font size.
        max_lines_overflow = measure_and_wrap_text(
            "字" * 60,
            box_width=80,
            box_height=500,
            style=TextStyle(font_size_px=30, min_font_size_px=30, color_hex="#000000", max_lines=1),
        )
        self.assertEqual(max_lines_overflow.fit_status, FitStatus.OVERFLOW)
        self.assertGreater(max_lines_overflow.overflow_px, 0)

    def test_kinsoku_punctuation_rules_and_align(self) -> None:
        text = "双层隔热随行杯，轻盈便携设计。多色可选（礼盒装）【精选款】，支持定制！"
        for align in (TextAlign.LEFT, TextAlign.CENTER, TextAlign.RIGHT):
            style = TextStyle(
                font_size_px=26,
                min_font_size_px=16,
                color_hex="#182633",
                max_lines=8,
                background_hex="#FFFFFF",
                align=align,
            )
            lb = measure_and_wrap_text(text, box_width=150, box_height=380, style=style)
            self.assertEqual(normalize_layout_text("".join(lb.lines)), normalize_layout_text(text))
            for line in lb.lines:
                self.assertNotIn(line[0], LINE_START_FORBIDDEN, f"bad line start: {line}")
                self.assertNotIn(line[-1], LINE_END_FORBIDDEN, f"bad line end: {line}")

    def test_wcag_fields_and_background_hex_from_style(self) -> None:
        style = TextStyle(
            font_size_px=20,
            min_font_size_px=16,
            color_hex="#FFFFFF",
            max_lines=2,
            background_hex="#182633",
            bold=True,
        )
        lb = measure_and_wrap_text("Lightweight body", box_width=300, box_height=120, style=style)
        self.assertEqual(lb.bg_hex, "#182633")
        self.assertEqual(lb.fg_hex, "#FFFFFF")
        self.assertEqual(lb.contrast_ratio, round(wcag_ratio("#FFFFFF", "#182633"), 4))
        self.assertEqual(lb.is_large_text, is_large_text(lb.font_size_px, True, 1.0))
        self.assertEqual(lb.wcag_pass, meets_wcag(lb.fg_hex, lb.bg_hex, is_large=lb.is_large_text))
        self.assertTrue(lb.wcag_pass)

    def test_measure_is_pure_and_writes_zero_files(self) -> None:
        style = TextStyle(font_size_px=30, min_font_size_px=12, color_hex="#182633", max_lines=3)
        with tempfile.TemporaryDirectory() as tmp:
            probe_dir = Path(tmp)
            before = sorted(p.relative_to(probe_dir).as_posix() for p in probe_dir.rglob("*"))
            with _chdir(probe_dir):
                lb = measure_and_wrap_text("纯测量不写任何文件，中文自动换行测试文本", box_width=140, box_height=200, style=style)
                self.assertEqual(lb.element_id, "measure")
            after = sorted(p.relative_to(probe_dir).as_posix() for p in probe_dir.rglob("*"))
            self.assertEqual(before, [])
            self.assertEqual(after, [])

    def test_blank_and_whitespace_text_still_valid_contract(self) -> None:
        style = TextStyle(font_size_px=20, min_font_size_px=10, color_hex="#000000")
        lb = measure_and_wrap_text("   ", box_width=100, box_height=100, style=style)
        self.assertTrue(lb.lines)
        self.assertEqual(normalize_layout_text("".join(lb.lines)), normalize_layout_text(lb.text))

    def test_explicit_missing_font_raises_font_not_found_both_strict_modes(self) -> None:
        style = TextStyle(font_size_px=24, min_font_size_px=12, color_hex="#182633")
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "no_such_font_face.ttf"
            for strict in (False, True):
                with self.subTest(strict=strict):
                    with self.assertRaises(ForgeError) as ctx:
                        measure_and_wrap_text("测试", box_width=200, box_height=100, style=style, font_path=missing, strict_fonts=strict)
                    err = ctx.exception
                    self.assertEqual(err.code, ErrorCode.FONT_NOT_FOUND)
                    self.assertEqual(err.exit_code, 4)
                    self.assertNotIn(str(Path(tmp)), str(err.to_dict()))
                    self.assertIn(missing.name, str(err.to_dict()))

    def test_ascii_only_font_fallback_and_strict_glyph_missing_in_measure(self) -> None:
        style = TextStyle(font_size_px=28, min_font_size_px=12, color_hex="#182633", max_lines=4, background_hex="#FFFFFF")
        with mock.patch("src.renderer.fonts.resolve_font", side_effect=fake_ascii_font):
            lb = measure_and_wrap_text("双层隔热随行杯", box_width=240, box_height=200, style=style, strict_fonts=False)
            self.assertTrue(lb.text.isascii(), lb.text)
            self.assertTrue(lb.text.strip())
            self.assertEqual(normalize_layout_text("".join(lb.lines)), normalize_layout_text(lb.text))

            with self.assertRaises(ForgeError) as ctx:
                measure_and_wrap_text("双层隔热随行杯", box_width=240, box_height=200, style=style, strict_fonts=True)
            err = ctx.exception
            self.assertEqual(err.code, ErrorCode.FONT_GLYPH_MISSING)
            self.assertEqual(err.exit_code, 4)
            self.assertIn("font", err.hint.lower())
            self.assertIn("CJK", err.hint)


if __name__ == "__main__":
    unittest.main()

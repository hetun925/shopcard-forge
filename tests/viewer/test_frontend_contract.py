from __future__ import annotations

import re
import unittest
from pathlib import Path

from src.viewer.api import build_preview_html
from tests.viewer._helpers import make_rich_bundle

VIEWER_SRC = Path(__file__).resolve().parents[2] / "src" / "viewer"


class FrontendFeatureStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.js = (VIEWER_SRC / "assets" / "workbench.js").read_text(encoding="utf-8")
        cls.css = (VIEWER_SRC / "assets" / "workbench.css").read_text(encoding="utf-8")
        cls.html = build_preview_html(make_rich_bundle())

    def test_four_kinds_and_ratios_present(self) -> None:
        for token in (
            "selling_point",
            "color_matrix",
            "sku_compare",
            "geometric_demo",
            "卖点主图 Selling",
            "色卡矩阵 Colors",
            "SKU 对比 SKU",
            "几何演示 Demo",
            '"1:1"',
            '"3:4"',
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.js)
                self.assertIn(token, self.html)
        self.assertIn("disabled", self.js)
        self.assertIn("findArtifact(state.kind, ratio)", self.js)
        self.assertIn("art.kind === kind && art.ratio === ratio", self.js)
        self.assertNotIn("split(\"-\")", self.js)

    def test_overlay_fields_and_percent_positioning(self) -> None:
        for token in (
            "safe_area_px",
            "text_boxes",
            "wcag_pass",
            "fit_status",
            "overflow_px",
            "within_safe_area",
            "contrast_ratio",
            "font_size_px",
            "data-el-id",
            "toFixed(4)",
            'style.left = (rect.x / art.width * 100).toFixed(4) + "%"',
            'style.top = (rect.y / art.height * 100).toFixed(4) + "%"',
            'style.width = (rect.width / art.width * 100).toFixed(4) + "%"',
            'style.height = (rect.height / art.height * 100).toFixed(4) + "%"',
            'state.fullPixel ? art.width + "px" : "100%"',
            "tb-overflow",
            "tb-safe",
            "tb-contrast",
            "tb-ok",
            "box-flash",
            "box-selected",
            "安全区 Safe Area",
            "三分网格",
            "安全区叠加",
            "文本框标注",
            "100% 原像素",
            "适宽",
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.html)

        for cls in ("tb-overflow", "tb-safe", "tb-contrast", "tb-ok", "box-flash"):
            self.assertIn(cls, self.css)
        self.assertIn("@keyframes boxFlash", self.css)
        self.assertIn("2px dashed #a855f7", self.css)
        self.assertIn("border: 2px dashed var(--cyan)", self.css)
        self.assertIn("pointer-events: none", self.css)
        self.assertIn("position: relative", self.css)
        self.assertIn("position: absolute", self.css)

    def test_compliance_panel_and_issue_link_logic(self) -> None:
        for token in (
            "codepoint_count",
            "utf16_units",
            "byte_count",
            "byte_encoding",
            "max_bytes",
            "lock_length",
            "lock_ok",
            "passed",
            "coverage_ratio",
            "keyword_score",
            "missing_keywords",
            "suggested_title",
            "对比替换建议",
            "mergeSpans(",
            'document.createElement("mark")',
            ".textContent =",
            "document.createTextNode",
            "related_artifact_id",
            "related_element_id",
            'setAttribute("data-el-id"',
            "scrollIntoView",
            'behavior: "smooth"',
            'block: "center"',
            "tabIndex = 0",
            'setAttribute("role", "button")',
            '"enter"',
            "ded-zero",
            '"提示"',
            "message_zh",
            "suggestions",
            "suggestion-chip",
            "未附加合规报告 / No compliance report attached",
            "FONT_FALLBACK_ASCII",
            "部分文字缺少系统字体字形，已显式降级为 ASCII 标签（非完整中文排版），建议安装 Noto Sans CJK 或指定 --font 后重渲染",
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.js)

        self.assertNotIn("clipboard", self.js.lower())

    def test_keyboard_shortcuts_and_guards(self) -> None:
        for token in (
            '"keydown"',
            'case "1":',
            'case "2":',
            'case "3":',
            'case "4":',
            'case "g":',
            'case "s":',
            'case "b":',
            "event.preventDefault()",
            '"INPUT"',
            '"TEXTAREA"',
            "isContentEditable",
        ):
            with self.subTest(token=token):
                self.assertIn(token, self.js)

    def test_css_design_and_offline_purity(self) -> None:
        for token in (":root", "--bg-page", "grid-template-columns", "@media", ".grade-A", ".grade-F", "border-radius"):
            self.assertIn(token, self.css)
        self.assertNotIn("@import", self.css)
        self.assertNotIn("url(", self.css)
        self.assertNotIn("http://", self.css)
        self.assertNotIn("https://", self.css)
        self.assertNotIn("<script", self.css.lower())

    def test_asset_files_are_lf_clean_utf8(self) -> None:
        for name in ("workbench.css", "workbench.js"):
            raw = (VIEWER_SRC / "assets" / name).read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r", raw)
            self.assertTrue(raw.endswith(b"\n"))
            text = raw.decode("utf-8")
            for line in text.split("\n"):
                self.assertFalse(line.endswith(" ") or line.endswith("\t"))

    def test_html_has_no_static_img_src_or_external_resource(self) -> None:
        self.assertIsNone(re.search(r'<img[^>]+\bsrc\s*=', self.html, flags=re.IGNORECASE))
        self.assertIsNone(re.search(r'<script[^>]+\bsrc\s*=', self.html, flags=re.IGNORECASE))
        self.assertNotIn("<link", self.html.lower())


if __name__ == "__main__":
    unittest.main()

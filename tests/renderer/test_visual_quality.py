from __future__ import annotations

import dataclasses
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from src.contracts import (
    ArtifactKind,
    AspectRatio,
    AttributeKV,
    DemoArtStyle,
    FitStatus,
    RenderOptions,
    SafeAreaRatios,
    SingleCardRequest,
    SkuItem,
    SuiteRenderRequest,
    parse_hex,
)
from src.contracts.color import contrast_ratio as wcag_ratio
from src.demo_data import make_demo_product
from src.renderer.api import render_card, render_suite
from src.renderer.layouts import resolve_color_columns
from tests.contracts._samples import sample_rule_pack

from tests.renderer._util import default_env_has_cjk_font


class VisualQualityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = sample_rule_pack()
        self.product = make_demo_product()

    def _render_default_suite(self, tmp: str) -> SuiteRenderResult:
        return render_suite(
            SuiteRenderRequest(product=self.product, rule_pack=self.pack),
            output_dir=Path(tmp),
        )

    def test_default_demo_all_text_boxes_pass_overflow_wcag_safe_area(self) -> None:
        has_cjk = default_env_has_cjk_font()
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self._render_default_suite(tmp)
            out = Path(tmp)
            for art in manifest.artifacts:
                self.assertGreater(len(art.text_boxes), 0, art.artifact_id)
                if has_cjk and "FONT_FALLBACK_ASCII" not in art.warnings:
                    for tb in art.text_boxes:
                        with self.subTest(art=art.artifact_id, box=tb.element_id):
                            self.assertNotEqual(tb.fit_status, FitStatus.OVERFLOW)
                            self.assertEqual(tb.overflow_px, 0)
                            self.assertTrue(tb.wcag_pass, f"{tb.element_id} contrast {tb.contrast_ratio} {tb.fg_hex}/{tb.bg_hex}")
                            self.assertTrue(tb.within_safe_area, f"{tb.element_id} ink {tb.ink_box} vs safe {art.safe_area_px}")
                            self.assertTrue(tb.ink_box.is_inside(art.safe_area_px))
                            # Verify bg_hex is an actual solid pixel color behind the glyphs on disk PNG.
                            self.assertEqual(tb.contrast_ratio, round(wcag_ratio(tb.fg_hex, tb.bg_hex), 4))
                else:
                    self.assertIn("FONT_FALLBACK_ASCII", manifest.warnings)

            # Every default box at scale=1.0 must have bg_hex pixels inside its ink_box on disk PNG.
            for art in manifest.artifacts:
                with Image.open(out / art.png_rel_path) as im:
                    rgb = im.convert("RGB")
                    for tb in art.text_boxes:
                        bg_rgb = parse_hex(tb.bg_hex)
                        crop = rgb.crop(
                            (
                                max(0, tb.ink_box.x),
                                max(0, tb.ink_box.y),
                                max(tb.ink_box.x + 1, tb.ink_box.right),
                                max(tb.ink_box.y + 1, tb.ink_box.bottom),
                            )
                        )
                        colors = [c for _n, c in (crop.getcolors(maxcolors=10_000_000) or [])]
                        self.assertIn(bg_rgb, colors, f"{art.artifact_id}:{tb.element_id} bg_hex mismatch on canvas")

            # Viewer cross-branch alignment: role == "title" carries verbatim product.title when not font-fallback.
            for art in manifest.artifacts:
                title_boxes = [tb for tb in art.text_boxes if tb.role == "title"]
                self.assertEqual(len(title_boxes), 1)
                if "FONT_FALLBACK_ASCII" not in art.warnings:
                    self.assertEqual(title_boxes[0].text, self.product.title)

    def test_color_matrix_21_codes_indices_and_swatch_colors_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            spec = SingleCardRequest(
                product=self.product,
                rule_pack=self.pack,
                kind=ArtifactKind.COLOR_MATRIX,
                ratio=AspectRatio.R1_1,
            )
            art = render_card(spec, output_dir=Path(tmp))
            texts = [tb.text for tb in art.text_boxes]
            for idx, sw in enumerate(self.product.colors, start=1):
                self.assertIn(sw.code, texts)
                self.assertIn(f"{idx:02d}", texts)
                self.assertIn(sw.name, texts)

            with Image.open(Path(tmp) / art.png_rel_path) as im:
                present = {c for _n, c in (im.convert("RGB").getcolors(maxcolors=10_000_000) or [])}
            for sw in self.product.colors:
                self.assertIn(parse_hex(sw.hex_color), present, f"swatch color {sw.hex_color} missing on canvas")

            # 21 swatches with default columns -> 5 columns, last row aligned in column 0, equal sizes.
            code_boxes = [tb for tb in art.text_boxes if tb.role == "swatch_code"]
            self.assertEqual(len(code_boxes), 21)
            xs = sorted({tb.box.x for tb in code_boxes})
            self.assertEqual(len(xs), 5)
            self.assertEqual(code_boxes[0].box.width, code_boxes[-1].box.width)
            self.assertEqual(code_boxes[0].box.height, code_boxes[-1].box.height)
            self.assertEqual(code_boxes[-1].box.x, code_boxes[0].box.x)
            self.assertGreater(code_boxes[-1].box.y, code_boxes[15].box.y)

    def test_color_columns_option_and_clamping(self) -> None:
        self.assertEqual(resolve_color_columns(21, None), 5)
        self.assertEqual(resolve_color_columns(1, None), 1)
        self.assertEqual(resolve_color_columns(64, None), 8)
        self.assertEqual(resolve_color_columns(21, 4), 4)
        self.assertEqual(resolve_color_columns(21, 16), 8)
        self.assertEqual(resolve_color_columns(3, 10), 3)
        self.assertEqual(resolve_color_columns(3, 1), 1)

        with tempfile.TemporaryDirectory() as tmp:
            spec = SingleCardRequest(
                product=self.product,
                rule_pack=self.pack,
                kind=ArtifactKind.COLOR_MATRIX,
                ratio=AspectRatio.R1_1,
                options=RenderOptions(color_columns=4),
            )
            art = render_card(spec, output_dir=Path(tmp))
            codes = [tb for tb in art.text_boxes if tb.role == "swatch_code"]
            self.assertEqual(len({tb.box.x for tb in codes}), 4)

    def test_all_four_motifs_distinct_and_render_cleanly(self) -> None:
        hashes: dict[str, str] = {}
        with tempfile.TemporaryDirectory() as tmp:
            for motif in ("orb", "arch", "stack", "wave"):
                prod = dataclasses.replace(
                    self.product,
                    demo_art=DemoArtStyle(
                        motif=motif,
                        primary_hex=self.product.demo_art.primary_hex,
                        secondary_hex=self.product.demo_art.secondary_hex,
                        accent_hex=self.product.demo_art.accent_hex,
                    ),
                )
                art = render_card(
                    SingleCardRequest(
                        product=prod,
                        rule_pack=self.pack,
                        kind=ArtifactKind.GEOMETRIC_DEMO,
                        ratio=AspectRatio.R1_1,
                    ),
                    output_dir=Path(tmp) / motif,
                )
                hashes[motif] = art.sha256_png
                for tb in art.text_boxes:
                    self.assertNotEqual(tb.fit_status, FitStatus.OVERFLOW)
                    self.assertTrue(tb.wcag_pass)
                    self.assertTrue(tb.within_safe_area)
        self.assertEqual(len(set(hashes.values())), 4)

    def test_english_demo_also_clean_with_cjk_or_latin_font(self) -> None:
        prod = make_demo_product(color_count=21, locale="en-US")
        pack = sample_rule_pack(language="en-US")
        with tempfile.TemporaryDirectory() as tmp:
            manifest = render_suite(
                SuiteRenderRequest(product=prod, rule_pack=pack),
                output_dir=Path(tmp),
            )
            for art in manifest.artifacts:
                for tb in art.text_boxes:
                    self.assertNotEqual(tb.fit_status, FitStatus.OVERFLOW, f"{art.artifact_id}:{tb.element_id}")
                    self.assertTrue(tb.wcag_pass)
                    self.assertTrue(tb.within_safe_area)

    def test_color_matrix_extreme_counts_and_custom_safe_area(self) -> None:
        custom_pack = dataclasses.replace(
            self.pack,
            safe_area_1x1=SafeAreaRatios(top=0.11, right=0.10, bottom=0.13, left=0.09),
            safe_area_3x4=SafeAreaRatios(top=0.09, right=0.09, bottom=0.16, left=0.10),
        )
        for count in (1, 6, 21, 64):
            prod = make_demo_product(color_count=count)
            with tempfile.TemporaryDirectory() as tmp:
                art = render_card(
                    SingleCardRequest(
                        product=prod,
                        rule_pack=custom_pack,
                        kind=ArtifactKind.COLOR_MATRIX,
                        ratio=AspectRatio.R3_4 if count == 21 else AspectRatio.R1_1,
                    ),
                    output_dir=Path(tmp),
                )
                code_boxes = [tb for tb in art.text_boxes if tb.role == "swatch_code"]
                self.assertEqual(len(code_boxes), count)
                for tb in art.text_boxes:
                    self.assertTrue(tb.ink_box.is_inside(art.safe_area_px) or tb.overflow_px > 0)
                    self.assertEqual(tb.wcag_pass, wcag_ratio(tb.fg_hex, tb.bg_hex) >= (3.0 if tb.is_large_text else 4.5))

    def test_sku_compare_spec_order_missing_dash_and_transpose(self) -> None:
        # 2 SKUs with unordered spec_columns + one missing attribute.
        skus = (
            SkuItem(
                sku_id="A",
                label="A 款",
                attributes=(AttributeKV("重量", "200 g"), AttributeKV("容量", "300 mL")),
                price_text="¥39",
                badge="热",
            ),
            SkuItem(
                sku_id="B",
                label="B 款",
                attributes=(AttributeKV("容量", "500 mL"), AttributeKV("杯高", "18 cm")),
                price_text="¥49",
                badge="新",
            ),
        )
        p_spec_cols = dataclasses.replace(self.product, skus=skus, spec_columns=("容量", "杯高", "重量"))
        with tempfile.TemporaryDirectory() as tmp:
            art = render_card(
                SingleCardRequest(
                    product=p_spec_cols,
                    rule_pack=self.pack,
                    kind=ArtifactKind.SKU_COMPARE,
                    ratio=AspectRatio.R1_1,
                ),
                output_dir=Path(tmp),
            )
            keys = [tb.text for tb in art.text_boxes if tb.role == "spec_key"]
            self.assertEqual(keys, ["容量", "杯高", "重量"])
            vals = [tb.text for tb in art.text_boxes if tb.role == "spec_value"]
            # Row order: 容量 (both present), 杯高 (A missing -> —), 重量 (B missing -> —).
            self.assertEqual(vals, ["300 mL", "500 mL", "—", "18 cm", "200 g", "—"])
            self.assertIn("A 款", [tb.text for tb in art.text_boxes if tb.role == "sku_label"])
            self.assertIn("¥39", [tb.text for tb in art.text_boxes if tb.role == "price"])
            self.assertIn("热", [tb.text for tb in art.text_boxes if tb.role == "badge"])

        # Empty spec_columns -> first-seen union order of attribute keys.
        p_no_cols = dataclasses.replace(self.product, skus=skus, spec_columns=())
        with tempfile.TemporaryDirectory() as tmp:
            art_u = render_card(
                SingleCardRequest(
                    product=p_no_cols,
                    rule_pack=self.pack,
                    kind=ArtifactKind.SKU_COMPARE,
                    ratio=AspectRatio.R1_1,
                    options=RenderOptions(emit_svg=False),
                ),
                output_dir=Path(tmp),
            )
            self.assertEqual(
                [tb.text for tb in art_u.text_boxes if tb.role == "spec_key"],
                ["重量", "容量", "杯高"],
            )

        # >3 SKUs transposes to SKU rows.
        skus5 = tuple(
            SkuItem(sku_id=f"K{i}", label=f"款式 {i}", attributes=(AttributeKV("容量", f"{300+i*50} mL"),), price_text=f"¥{30+i}", badge="款")
            for i in range(5)
        )
        p5 = dataclasses.replace(self.product, skus=skus5, spec_columns=("容量",))
        with tempfile.TemporaryDirectory() as tmp:
            art5 = render_card(
                SingleCardRequest(
                    product=p5,
                    rule_pack=self.pack,
                    kind=ArtifactKind.SKU_COMPARE,
                    ratio=AspectRatio.R1_1,
                ),
                output_dir=Path(tmp),
            )
            self.assertEqual(len([tb for tb in art5.text_boxes if tb.role == "spec_key"]), 1)
            self.assertEqual(len([tb for tb in art5.text_boxes if tb.role == "sku_label"]), 5)
            self.assertEqual(len([tb for tb in art5.text_boxes if tb.role == "spec_value"]), 5)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import dataclasses
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

from src.contracts import (
    ArtifactKind,
    AspectRatio,
    ErrorCode,
    ForgeError,
    RenderOptions,
    SingleCardRequest,
    SuiteRenderRequest,
)
from src.demo_data import make_demo_product
from src.renderer import fonts
from src.renderer.api import render_card, render_suite
from tests.contracts._samples import sample_rule_pack

from tests.renderer._util import fake_ascii_font, image_color_set


class InputAndFontTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = sample_rule_pack()
        self.product = make_demo_product()

    def test_user_image_composite_strips_exif_and_uses_photo_pixels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pics = root / "pics"
            pics.mkdir()

            lossless = Image.new("RGB", (640, 800), (17, 94, 141))
            ImageDraw.Draw(lossless).rectangle((80, 80, 560, 720), fill=(224, 176, 132))
            lossless_path = pics / "lossless.png"
            lossless.save(lossless_path, format="PNG")

            exif_photo = Image.new("RGB", (800, 600), "#8FA98F")
            exif = Image.Exif()
            exif[0x010E] = "synthetic-test-exif-note"
            exif[0x0110] = 800
            jpg_path = pics / "with_exif.jpg"
            exif_photo.save(jpg_path, format="JPEG", quality=92, exif=exif.tobytes())

            prod_png = dataclasses.replace(self.product, image_rel_path="pics/lossless.png")
            art_png = render_card(
                SingleCardRequest(
                    product=prod_png,
                    rule_pack=self.pack,
                    kind=ArtifactKind.SELLING_POINT,
                    ratio=AspectRatio.R3_4,
                    asset_root=root,
                ),
                output_dir=root / "out_png",
            )
            with Image.open(root / "out_png" / art_png.png_rel_path) as im:
                self.assertEqual(len(im.getexif()), 0)
                self.assertNotIn("exif", im.info)
                self.assertNotIn("icc_profile", im.info)
                colors = image_color_set(im)
            self.assertIn((17, 94, 141), colors)
            self.assertIn((224, 176, 132), colors)

            prod_jpg = dataclasses.replace(self.product, image_rel_path="pics/with_exif.jpg")
            art_jpg = render_card(
                SingleCardRequest(
                    product=prod_jpg,
                    rule_pack=self.pack,
                    kind=ArtifactKind.SELLING_POINT,
                    ratio=AspectRatio.R1_1,
                    options=RenderOptions(emit_svg=True),
                    asset_root=root,
                ),
                output_dir=root / "out_jpg",
            )
            raw_png = (root / "out_jpg" / art_jpg.png_rel_path).read_bytes()
            self.assertNotIn(b"synthetic-test-exif-note", raw_png)
            self.assertNotIn(b"eXIf", raw_png)
            with Image.open(root / "out_jpg" / art_jpg.png_rel_path) as im:
                self.assertEqual(len(im.getexif()), 0)

    def test_missing_and_corrupt_user_image_raise_contract_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pics").mkdir()
            bad_path = root / "pics" / "corrupt.png"
            bad_path.write_bytes(b"this is definitely not a PNG image")

            missing_prod = dataclasses.replace(self.product, image_rel_path="pics/does_not_exist.png")
            with self.assertRaises(ForgeError) as ctx_missing:
                render_card(
                    SingleCardRequest(
                        product=missing_prod,
                        rule_pack=self.pack,
                        kind=ArtifactKind.SELLING_POINT,
                        ratio=AspectRatio.R1_1,
                        asset_root=root,
                    ),
                    output_dir=root / "out_missing",
                )
            self.assertEqual(ctx_missing.exception.code, ErrorCode.INPUT_NOT_FOUND)
            self.assertEqual(ctx_missing.exception.exit_code, 3)

            bad_prod = dataclasses.replace(self.product, image_rel_path="pics/corrupt.png")
            with self.assertRaises(ForgeError) as ctx_bad:
                render_card(
                    SingleCardRequest(
                        product=bad_prod,
                        rule_pack=self.pack,
                        kind=ArtifactKind.SELLING_POINT,
                        ratio=AspectRatio.R1_1,
                        asset_root=root,
                    ),
                    output_dir=root / "out_bad",
                )
            self.assertEqual(ctx_bad.exception.code, ErrorCode.IO_READ_FAILED)
            self.assertNotIn(str(root), json.dumps(ctx_bad.exception.to_dict()))

            # Non-selling_point kinds ignore image_rel_path and still render pure vector cards.
            other = render_card(
                SingleCardRequest(
                    product=missing_prod,
                    rule_pack=self.pack,
                    kind=ArtifactKind.GEOMETRIC_DEMO,
                    ratio=AspectRatio.R1_1,
                    asset_root=root,
                ),
                output_dir=root / "out_geo",
            )
            self.assertTrue((root / "out_geo" / other.png_rel_path).is_file())

    def test_missing_colors_or_skus_raise_invalid_argument_without_partial_outputs(self) -> None:
        cases = (
            (dataclasses.replace(self.product, colors=()), ArtifactKind.COLOR_MATRIX, "colors"),
            (dataclasses.replace(self.product, skus=()), ArtifactKind.SKU_COMPARE, "skus"),
        )
        for prod, kind, field in cases:
            with self.subTest(kind=kind):
                with tempfile.TemporaryDirectory() as tmp:
                    base = Path(tmp)
                    out_card = base / "card"
                    with self.assertRaises(ForgeError) as ctx1:
                        render_card(
                            SingleCardRequest(
                                product=prod,
                                rule_pack=self.pack,
                                kind=kind,
                                ratio=AspectRatio.R1_1,
                            ),
                            output_dir=out_card,
                        )
                    self.assertEqual(ctx1.exception.code, ErrorCode.INVALID_ARGUMENT)
                    self.assertEqual(ctx1.exception.exit_code, 2)
                    self.assertFalse(out_card.exists() and any(p.is_file() for p in out_card.rglob("*")))

                    out_suite = base / "suite"
                    with self.assertRaises(ForgeError) as ctx2:
                        render_suite(
                            SuiteRenderRequest(
                                product=prod,
                                rule_pack=self.pack,
                                kinds=(ArtifactKind.SELLING_POINT, kind),
                                aspects=(AspectRatio.R1_1,),
                            ),
                            output_dir=out_suite,
                        )
                    self.assertEqual(ctx2.exception.code, ErrorCode.INVALID_ARGUMENT)
                    # Upfront validation prevents partial selling_point files or manifest.json.
                    self.assertFalse(out_suite.exists() and any(p.is_file() for p in out_suite.rglob("*")))
                    self.assertFalse((out_suite / "manifest.json").exists())

    def test_selling_point_and_geometric_demo_work_with_empty_colors_and_skus(self) -> None:
        prod = dataclasses.replace(self.product, colors=(), skus=())
        with tempfile.TemporaryDirectory() as tmp:
            for kind in (ArtifactKind.SELLING_POINT, ArtifactKind.GEOMETRIC_DEMO):
                art = render_card(
                    SingleCardRequest(
                        product=prod,
                        rule_pack=self.pack,
                        kind=kind,
                        ratio=AspectRatio.R1_1,
                        options=RenderOptions(emit_svg=False),
                    ),
                    output_dir=Path(tmp) / kind.value,
                )
                self.assertTrue((Path(tmp) / kind.value / art.png_rel_path).is_file())

    def test_explicit_font_path_missing_or_corrupt_always_font_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            corrupt_font = root / "fake_font.ttf"
            corrupt_font.write_bytes(b"not-a-truetype-font")

            for fp in (root / "missing_font.ttf", corrupt_font):
                for strict in (False, True):
                    with self.subTest(font=fp.name, strict=strict):
                        opts = RenderOptions(font_path=fp, strict_fonts=strict, emit_svg=False)
                        with self.assertRaises(ForgeError) as ctx:
                            render_card(
                                SingleCardRequest(
                                    product=self.product,
                                    rule_pack=self.pack,
                                    kind=ArtifactKind.GEOMETRIC_DEMO,
                                    ratio=AspectRatio.R1_1,
                                    options=opts,
                                ),
                                output_dir=root / f"out_{fp.stem}_{strict}",
                            )
                        err = ctx.exception
                        self.assertEqual(err.code, ErrorCode.FONT_NOT_FOUND)
                        self.assertEqual(err.exit_code, 4)
                        serialized = json.dumps(err.to_dict(), ensure_ascii=False)
                        self.assertNotIn(str(root), serialized)
                        self.assertIn(fp.name, serialized)

    def test_env_font_variable_used_when_loadable_and_ignored_when_broken(self) -> None:
        real_font = fonts.resolve_font_source(None)
        if real_font is not None:
            with mock.patch.dict(os.environ, {"SHOPCARD_FORGE_FONT": str(real_font)}, clear=False):
                self.assertEqual(fonts.resolve_font_source(None), Path(real_font))
        with mock.patch.dict(os.environ, {"SHOPCARD_FORGE_FONT": str(Path("nonexistent") / "no_font.ttf")}, clear=False):
            fallback = fonts.resolve_font_source(None)
            self.assertNotEqual(str(fallback or ""), str(Path("nonexistent") / "no_font.ttf"))

    def test_ascii_only_font_forces_fallback_non_strict_and_raises_strict(self) -> None:
        with mock.patch("src.renderer.fonts.resolve_font_source", return_value=None), mock.patch(
            "src.renderer.fonts.resolve_font", side_effect=fake_ascii_font
        ):
            with tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                # Non-strict: suite succeeds with FONT_FALLBACK_ASCII and pure ASCII laid-out text.
                manifest = render_suite(
                    SuiteRenderRequest(product=self.product, rule_pack=self.pack),
                    output_dir=base / "non_strict",
                )
                self.assertIn("FONT_FALLBACK_ASCII", manifest.warnings)
                self.assertIn("FONT_FALLBACK_ASCII", json.loads((base / "non_strict" / "manifest.json").read_text(encoding="utf-8"))["warnings"])
                for art in manifest.artifacts:
                    self.assertIn("FONT_FALLBACK_ASCII", art.warnings)
                    self.assertGreater(len(art.text_boxes), 0)
                    for tb in art.text_boxes:
                        self.assertTrue(tb.text.isascii(), f"{tb.element_id} fallback text not ASCII: {tb.text!r}")
                        self.assertTrue(tb.wcag_pass)
                        self.assertGreaterEqual(tb.font_size_px, 1)
                # Fallback is lossless with respect to the *actual* laid-out ASCII text.
                for art in manifest.artifacts:
                    for tb in art.text_boxes:
                        joined = "".join(tb.lines)
                        self.assertEqual("".join(joined.split()), "".join(tb.text.split()))

                # Strict: any Chinese text raises FONT_GLYPH_MISSING (exit 4), no absolute paths leaked.
                with self.assertRaises(ForgeError) as ctx:
                    render_card(
                        SingleCardRequest(
                            product=self.product,
                            rule_pack=self.pack,
                            kind=ArtifactKind.SELLING_POINT,
                            ratio=AspectRatio.R1_1,
                            options=RenderOptions(strict_fonts=True),
                        ),
                        output_dir=base / "strict",
                    )
                err = ctx.exception
                self.assertEqual(err.code, ErrorCode.FONT_GLYPH_MISSING)
                self.assertEqual(err.exit_code, 4)
                self.assertNotIn(str(base), json.dumps(err.to_dict(), ensure_ascii=False))

                # Pure ASCII English product still renders fine under strict ASCII-only font.
                en_prod = make_demo_product(locale="en-US")
                en_art = render_card(
                    SingleCardRequest(
                        product=en_prod,
                        rule_pack=self.pack,
                        kind=ArtifactKind.SKU_COMPARE,
                        ratio=AspectRatio.R1_1,
                        options=RenderOptions(strict_fonts=True, emit_svg=False),
                    ),
                    output_dir=base / "strict_en",
                )
                self.assertNotIn("FONT_FALLBACK_ASCII", en_art.warnings)


if __name__ == "__main__":
    unittest.main()

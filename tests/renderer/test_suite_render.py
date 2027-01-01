from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from src.contracts import (
    KIND_ORDER,
    RATIO_ORDER,
    ArtifactKind,
    AspectRatio,
    RenderOptions,
    SingleCardRequest,
    SuiteRenderRequest,
    SuiteRenderResult,
    artifact_id_for,
    validate_payload,
)
from src.demo_data import make_demo_product
from src.renderer.api import measure_and_wrap_text, render_card, render_suite
from tests.contracts._samples import sample_rule_pack

REPO_ROOT = Path(__file__).resolve().parents[2]


def _png_chunk_types(data: bytes) -> list[bytes]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    chunks: list[bytes] = []
    while pos + 12 <= len(data):
        length = int.from_bytes(data[pos : pos + 4], "big")
        ctype = data[pos + 4 : pos + 8]
        chunks.append(ctype)
        pos += 12 + length
        if ctype == b"IEND":
            break
    return chunks


class SuiteRenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = sample_rule_pack()
        self.product = make_demo_product()

    def test_public_signatures_match_frozen_skeleton(self) -> None:
        import inspect

        sig_card = inspect.signature(render_card)
        self.assertEqual(list(sig_card.parameters), ["spec", "output_dir"])
        self.assertEqual(sig_card.parameters["output_dir"].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(sig_card.parameters["output_dir"].default, inspect.Parameter.empty)

        sig_suite = inspect.signature(render_suite)
        self.assertEqual(list(sig_suite.parameters), ["request", "output_dir"])
        self.assertEqual(sig_suite.parameters["output_dir"].kind, inspect.Parameter.KEYWORD_ONLY)

        sig_measure = inspect.signature(measure_and_wrap_text)
        self.assertEqual(
            list(sig_measure.parameters),
            ["text", "box_width", "box_height", "style", "font_path", "strict_fonts"],
        )
        for name in ("box_width", "box_height", "style", "font_path", "strict_fonts"):
            self.assertEqual(sig_measure.parameters[name].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertEqual(sig_measure.parameters["font_path"].default, None)
        self.assertIs(sig_measure.parameters["strict_fonts"].default, False)

    def test_default_suite_produces_eight_valid_cards_in_canonical_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "render_out"
            req = SuiteRenderRequest(product=self.product, rule_pack=self.pack)
            manifest = render_suite(req, output_dir=out)

            self.assertIsInstance(manifest, SuiteRenderResult)
            expected_pairs = [(k, r) for k in KIND_ORDER for r in RATIO_ORDER]
            expected_ids = [artifact_id_for(k, r) for k, r in expected_pairs]
            self.assertEqual([a.artifact_id for a in manifest.artifacts], expected_ids)
            self.assertEqual(len(manifest.artifacts), 8)
            self.assertEqual(len({a.artifact_id for a in manifest.artifacts}), 8)

            validate_payload(manifest.to_dict(), "suite_render_result.schema.json")
            manifest_disk = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest_disk, manifest.to_dict())
            self.assertEqual(SuiteRenderResult.from_dict(manifest_disk, validate=True), manifest)

            self.assertEqual(manifest.platform, self.pack.platform_id)
            self.assertEqual(manifest.product_id, self.product.product_id)
            self.assertEqual(manifest.rule_pack_id, self.pack.pack_id)
            self.assertEqual(manifest.rule_pack_version, self.pack.version)
            self.assertEqual(manifest.seed, req.options.seed)

            hashes = set()
            kinds_to_hashes: dict[ArtifactKind, set[str]] = {}
            for art, (kind, ratio) in zip(manifest.artifacts, expected_pairs):
                with self.subTest(artifact=art.artifact_id):
                    self.assertEqual(art.kind, kind)
                    self.assertEqual(art.ratio, ratio)
                    aid = artifact_id_for(kind, ratio)
                    self.assertEqual(art.artifact_id, aid)
                    self.assertEqual(art.png_rel_path, f"images/{aid}.png")
                    self.assertEqual(art.svg_rel_path, f"images/{aid}.svg")

                    png_path = out / art.png_rel_path
                    svg_path = out / str(art.svg_rel_path)
                    self.assertTrue(png_path.is_file())
                    self.assertTrue(svg_path.is_file())

                    png_bytes = png_path.read_bytes()
                    self.assertEqual(art.sha256_png, hashlib.sha256(png_bytes).hexdigest())
                    self.assertNotIn(b"tIME", _png_chunk_types(png_bytes))
                    self.assertNotIn(b"iCCP", _png_chunk_types(png_bytes))
                    self.assertNotIn(b"eXIf", _png_chunk_types(png_bytes))

                    svg_bytes = svg_path.read_bytes()
                    self.assertEqual(art.sha256_svg, hashlib.sha256(svg_bytes).hexdigest())
                    self.assertNotIn(b"\r", svg_bytes)
                    self.assertTrue(svg_bytes.endswith(b"\n"))

                    with Image.open(png_path) as im:
                        expected_size = (1080, 1080) if ratio is AspectRatio.R1_1 else (1080, 1440)
                        self.assertEqual(im.size, expected_size)
                        self.assertEqual(im.format, "PNG")
                        colors = im.convert("RGB").getcolors(maxcolors=10_000_000)
                        self.assertIsNotNone(colors)
                        self.assertGreater(len(colors or []), 30)
                        self.assertEqual(im.getexif().get(0x010E, None), None)

                    root = ET.fromstring(svg_bytes)
                    self.assertEqual(root.attrib.get("viewBox"), f"0 0 {art.width} {art.height}")

                    validate_payload(art.to_dict(), "rendered_artifact.schema.json")
                    self.assertEqual(art.safe_area_px, self.pack.safe_area_for(ratio).to_px_rect(art.width, art.height))
                    self.assertEqual(len({tb.element_id for tb in art.text_boxes}), len(art.text_boxes))
                    hashes.add(art.sha256_png)
                    kinds_to_hashes.setdefault(kind, set()).add(art.sha256_png)

            self.assertEqual(len(hashes), 8)
            for kind, group in kinds_to_hashes.items():
                self.assertEqual(len(group), 2, f"{kind} ratios should differ")

            # Exact file set: manifest.json + 8 PNG + 8 SVG, zero temp leftovers.
            all_files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
            expected_files = sorted(
                ["manifest.json"]
                + [f"images/{aid}.png" for aid in expected_ids]
                + [f"images/{aid}.svg" for aid in expected_ids]
            )
            self.assertEqual(all_files, expected_files)

    def test_render_card_writes_only_single_card_and_no_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            spec = SingleCardRequest(
                product=self.product,
                rule_pack=self.pack,
                kind=ArtifactKind.COLOR_MATRIX,
                ratio=AspectRatio.R1_1,
                options=RenderOptions(emit_svg=False),
            )
            art = render_card(spec, output_dir=out)
            self.assertIsNone(art.svg_rel_path)
            self.assertIsNone(art.sha256_svg)
            files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
            self.assertEqual(files, [art.png_rel_path])
            self.assertFalse((out / "manifest.json").exists())
            self.assertFalse(any(out.rglob("*.svg")))

    def test_render_card_matches_render_suite_output_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            single_out = base / "single"
            suite_out = base / "suite"
            opts = RenderOptions(seed=123, emit_svg=True)
            spec = SingleCardRequest(
                product=self.product,
                rule_pack=self.pack,
                kind=ArtifactKind.GEOMETRIC_DEMO,
                ratio=AspectRatio.R3_4,
                options=opts,
            )
            single_art = render_card(spec, output_dir=single_out)
            suite = render_suite(
                SuiteRenderRequest(
                    product=self.product,
                    rule_pack=self.pack,
                    kinds=(ArtifactKind.GEOMETRIC_DEMO,),
                    aspects=(AspectRatio.R3_4,),
                    options=opts,
                ),
                output_dir=suite_out,
            )
            self.assertEqual(single_art.sha256_png, suite.artifacts[0].sha256_png)
            self.assertEqual(single_art.sha256_svg, suite.artifacts[0].sha256_svg)
            self.assertEqual(
                (single_out / single_art.png_rel_path).read_bytes(),
                (suite_out / suite.artifacts[0].png_rel_path).read_bytes(),
            )

    def test_scale_quarter_dimensions_and_svg_toggle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            req = SuiteRenderRequest(
                product=self.product,
                rule_pack=self.pack,
                options=RenderOptions(scale=0.25, emit_svg=True),
            )
            manifest = render_suite(req, output_dir=out)
            for art in manifest.artifacts:
                expected_size = (270, 270) if art.ratio is AspectRatio.R1_1 else (270, 360)
                self.assertEqual((art.width, art.height), expected_size)
                with Image.open(out / art.png_rel_path) as im:
                    self.assertEqual(im.size, expected_size)
                self.assertIsNotNone(art.svg_rel_path)
                self.assertIsNotNone(art.sha256_svg)

            # Re-render into the same directory with emit_svg=False removes stale SVGs.
            req_no_svg = SuiteRenderRequest(
                product=self.product,
                rule_pack=self.pack,
                options=RenderOptions(scale=0.25, emit_svg=False),
            )
            manifest2 = render_suite(req_no_svg, output_dir=out)
            self.assertFalse(any(out.rglob("*.svg")))
            for art in manifest2.artifacts:
                self.assertIsNone(art.svg_rel_path)
                self.assertIsNone(art.sha256_svg)

    def test_single_card_pure_pil_roundtrip_decodes_png_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            spec = SingleCardRequest(
                product=self.product,
                rule_pack=self.pack,
                kind=ArtifactKind.GEOMETRIC_DEMO,
                ratio=AspectRatio.R1_1,
            )
            art = render_card(spec, output_dir=Path(tmp))
            raw = (Path(tmp) / art.png_rel_path).read_bytes()
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                self.assertEqual(im.size, (1080, 1080))


if __name__ == "__main__":
    unittest.main()

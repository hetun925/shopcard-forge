from __future__ import annotations

import base64
import dataclasses
import io
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from src.contracts import ArtifactKind, AspectRatio, SingleCardRequest, SuiteRenderRequest
from src.demo_data import make_demo_product
from src.renderer.api import render_card, render_suite
from tests.contracts._samples import sample_rule_pack

from tests.renderer._util import load_xss_payloads


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _fill_product_fields(base, payloads: list[str], offset: int):
    n = len(payloads)

    def p(delta: int) -> str:
        return payloads[(offset + delta) % n]

    colors = list(base.colors)
    colors[0] = dataclasses.replace(colors[0], name=p(5)[:60])
    colors[1] = dataclasses.replace(colors[1], name=p(9)[:60])
    skus = list(base.skus)
    skus[0] = dataclasses.replace(
        skus[0],
        label=p(6)[:80],
        badge=p(8)[:24] if len(p(8)) <= 24 and p(8).strip() else "<b>t</b>",
        price_text=p(7)[:40] if p(7).strip() else "P",
    )
    badge_candidate = p(4)
    badge_text = badge_candidate[:24] if badge_candidate.strip() else "DEMO"
    return dataclasses.replace(
        base,
        title=p(0)[:500],
        subtitle=p(1)[:200] if p(1).strip() else "",
        selling_points=(p(2)[:120], p(3)[:120]),
        badge_text=badge_text,
        colors=tuple(colors),
        skus=tuple(skus),
    )


class XssAndSvgTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = sample_rule_pack()
        self.base_product = make_demo_product()

    def test_xss_payloads_escaped_in_svg_and_png_normal(self) -> None:
        payloads = load_xss_payloads()
        self.assertGreater(len(payloads), 5)

        # Three products with rotated payload placement put every payload in title and across fields.
        offsets = (0, 3, 7)
        expected_title_texts: set[str] = set()
        with tempfile.TemporaryDirectory() as tmp:
            base_out = Path(tmp)
            for group_idx, offset in enumerate(offsets):
                out = base_out / f"group_{group_idx}"
                prod = _fill_product_fields(self.base_product, payloads, offset)
                expected_title_texts.add(prod.title)
                manifest = render_suite(
                    SuiteRenderRequest(product=prod, rule_pack=self.pack),
                    output_dir=out,
                )
                self.assertEqual(len(manifest.artifacts), 8)
                for art in manifest.artifacts:
                    svg_path = out / str(art.svg_rel_path)
                    png_path = out / art.png_rel_path
                    raw_svg = svg_path.read_bytes()
                    self.assertNotIn(b"\r", raw_svg)
                    svg_text = raw_svg.decode("utf-8")
                    self.assertNotIn("<script", svg_text.lower())
                    self.assertNotIn("</script", svg_text.lower())
                    self.assertNotIn("<img", svg_text.lower())

                    root = ET.fromstring(raw_svg)
                    for el in root.iter():
                        tag = _local_name(str(el.tag)).lower()
                        self.assertNotEqual(tag, "script")
                        self.assertFalse(tag.endswith("script"))
                        self.assertNotIn(tag, ("iframe", "object", "embed"))
                        for attr_name in el.attrib:
                            self.assertFalse(attr_name.lower().startswith("on"), f"event handler attr {attr_name}")

                    with Image.open(png_path) as im:
                        im.load()
                        self.assertEqual(im.size, (art.width, art.height))
                        colors = im.convert("RGB").getcolors(maxcolors=10_000_000)
                        self.assertIsNotNone(colors)
                        self.assertGreater(len(colors or []), 30)

                expected = {"manifest.json"}
                for art in manifest.artifacts:
                    expected.add(art.png_rel_path)
                    if art.svg_rel_path is not None:
                        expected.add(art.svg_rel_path)
                actual = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
                self.assertEqual(actual, expected)
                self.assertEqual(list(out.rglob("*.tmp")), [])

        self.assertEqual(len(expected_title_texts), 3)

    def test_every_payload_in_title_svg_parses_without_script(self) -> None:
        for idx, payload in enumerate(load_xss_payloads()):
            with self.subTest(idx=idx):
                prod = dataclasses.replace(self.base_product, title=payload[:500])
                with tempfile.TemporaryDirectory() as tmp:
                    art = render_card(
                        SingleCardRequest(
                            product=prod,
                            rule_pack=self.pack,
                            kind=ArtifactKind.SELLING_POINT,
                            ratio=AspectRatio.R1_1,
                        ),
                        output_dir=Path(tmp),
                    )
                    raw_svg = (Path(tmp) / str(art.svg_rel_path)).read_bytes()
                    root = ET.fromstring(raw_svg)
                    self.assertFalse(any(_local_name(str(el.tag)).lower() == "script" for el in root.iter()))
                    self.assertNotIn("<script", raw_svg.decode("utf-8").lower())

    def test_user_photo_svg_embeds_data_uri_and_parses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root_dir = Path(tmp)
            im = Image.new("RGB", (300, 200), "#264653")
            photo = root_dir / "photo.png"
            im.save(photo, format="PNG")
            prod = dataclasses.replace(self.base_product, image_rel_path="photo.png")
            art = render_card(
                SingleCardRequest(
                    product=prod,
                    rule_pack=self.pack,
                    kind=ArtifactKind.SELLING_POINT,
                    ratio=AspectRatio.R1_1,
                    asset_root=root_dir,
                ),
                output_dir=root_dir / "rendered",
            )
            svg_bytes = (root_dir / "rendered" / str(art.svg_rel_path)).read_bytes()
            svg_root = ET.fromstring(svg_bytes)
            images = [el for el in svg_root.iter() if _local_name(str(el.tag)) == "image"]
            self.assertEqual(len(images), 1)
            href = images[0].attrib.get("href", "")
            self.assertTrue(href.startswith("data:image/png;base64,"))
            embedded = base64.b64decode(href.split(",", 1)[1])
            with Image.open(io.BytesIO(embedded)) as decoded:
                self.assertEqual(decoded.format, "PNG")


if __name__ == "__main__":
    unittest.main()

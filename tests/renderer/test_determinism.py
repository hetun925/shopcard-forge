from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.contracts import (
    ArtifactKind,
    AspectRatio,
    RenderOptions,
    SingleCardRequest,
    SuiteRenderRequest,
    ratio_slug,
)
from src.demo_data import make_demo_product
from src.renderer.api import measure_and_wrap_text, render_card, render_suite
from tests.contracts._samples import sample_rule_pack
from src.contracts import TextStyle

REPO_ROOT = Path(__file__).resolve().parents[2]


def _snapshot_files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"), key=lambda item: item.as_posix())
        if p.is_file()
    }


class DeterminismTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = sample_rule_pack()
        self.product = make_demo_product()

    def test_two_directories_render_byte_identical_png_svg_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            out_a = base / "a"
            out_b = base / "nested" / "b"
            req = SuiteRenderRequest(product=self.product, rule_pack=self.pack)
            m1 = render_suite(req, output_dir=out_a)
            m2 = render_suite(req, output_dir=out_b)
            self.assertEqual(m1.to_dict(), m2.to_dict())
            snap_a = _snapshot_files(out_a)
            snap_b = _snapshot_files(out_b)
            self.assertEqual(set(snap_a), set(snap_b))
            for rel in snap_a:
                self.assertEqual(snap_a[rel], snap_b[rel], f"bytes differ for {rel}")

    def test_seed_changes_geometric_demo_png_and_same_seed_repeats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for ratio in (AspectRatio.R1_1, AspectRatio.R3_4):
                h_by_seed: dict[int, str] = {}
                for seed in (42, 43, 2027):
                    art = render_card(
                        SingleCardRequest(
                            product=self.product,
                            rule_pack=self.pack,
                            kind=ArtifactKind.GEOMETRIC_DEMO,
                            ratio=ratio,
                            options=RenderOptions(seed=seed, emit_svg=True),
                        ),
                        output_dir=base / f"geo_{ratio_slug(ratio)}_{seed}",
                    )
                    h_by_seed[seed] = art.sha256_png
                self.assertEqual(len(set(h_by_seed.values())), 3, f"seed did not change geometric_demo for {ratio}")

            repeat_1 = render_card(
                SingleCardRequest(
                    product=self.product,
                    rule_pack=self.pack,
                    kind=ArtifactKind.GEOMETRIC_DEMO,
                    ratio=AspectRatio.R1_1,
                    options=RenderOptions(seed=98765),
                ),
                output_dir=base / "r1",
            )
            repeat_2 = render_card(
                SingleCardRequest(
                    product=self.product,
                    rule_pack=self.pack,
                    kind=ArtifactKind.GEOMETRIC_DEMO,
                    ratio=AspectRatio.R1_1,
                    options=RenderOptions(seed=98765),
                ),
                output_dir=base / "r2",
            )
            self.assertEqual(repeat_1.sha256_png, repeat_2.sha256_png)
            self.assertEqual(repeat_1.sha256_svg, repeat_2.sha256_svg)

    def test_global_random_state_not_mutated(self) -> None:
        state_before = random.getstate()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            measure_and_wrap_text(
                "随机性检查文本 random check",
                box_width=200,
                box_height=120,
                style=TextStyle(font_size_px=24, min_font_size_px=12, color_hex="#182633"),
            )
            render_suite(
                SuiteRenderRequest(
                    product=self.product,
                    rule_pack=self.pack,
                    kinds=(ArtifactKind.GEOMETRIC_DEMO, ArtifactKind.SELLING_POINT),
                    aspects=(AspectRatio.R1_1,),
                ),
                output_dir=out,
            )
        self.assertEqual(random.getstate(), state_before)

    def test_subprocess_pythonhashseed_independence(self) -> None:
        script = (
            "import json, sys\n"
            "from pathlib import Path\n"
            "from src.contracts import SuiteRenderRequest, RenderOptions, sha256_bytes\n"
            "from src.demo_data import make_demo_product\n"
            "from src.renderer.api import render_suite\n"
            "from tests.contracts._samples import sample_rule_pack\n"
            "out = Path(sys.argv[1])\n"
            "m = render_suite(SuiteRenderRequest(product=make_demo_product(), rule_pack=sample_rule_pack(), options=RenderOptions(seed=77)), output_dir=out)\n"
            "digests = {a.artifact_id: a.sha256_png for a in m.artifacts}\n"
            "for a in m.artifacts:\n"
            "    if a.svg_rel_path:\n"
            "        digests[a.svg_rel_path] = sha256_bytes((out / a.svg_rel_path).read_bytes())\n"
            "digests['manifest.json'] = hashlib_sha((out / 'manifest.json').read_bytes())\n"
            "print(json.dumps(digests, sort_keys=True))\n"
        )
        # Inject hashlib import cleanly without line-level ambiguity.
        script = "import hashlib\ndef hashlib_sha(b): return hashlib.sha256(b).hexdigest()\n" + script

        results: dict[str, dict[str, str]] = {}
        with tempfile.TemporaryDirectory() as tmp:
            for seed_str in ("1", "2"):
                env = dict(os.environ)
                env["PYTHONHASHSEED"] = seed_str
                env["SHOPCARD_FORGE_FONT"] = ""
                proc = subprocess.run(
                    [sys.executable, "-c", script, str(Path(tmp) / f"out_{seed_str}")],
                    cwd=str(REPO_ROOT),
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=180,
                )
                self.assertEqual(proc.returncode, 0, f"subprocess failed: {proc.stderr[-1500:]}")
                results[seed_str] = json.loads(proc.stdout.strip().splitlines()[-1])

        self.assertEqual(results["1"], results["2"])
        self.assertEqual(len(results["1"]), 17)  # 8 PNG + 8 SVG + manifest.json


if __name__ == "__main__":
    unittest.main()

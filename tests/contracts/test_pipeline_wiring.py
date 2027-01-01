from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from src.cli import main
from src.contracts import (
    ArtifactKind,
    AspectRatio,
    ComplianceReport,
    EmbeddedAsset,
    ErrorCode,
    ForgeError,
    PreviewBundle,
    PreviewWriteResult,
    ReportFormat,
    SuiteRenderResult,
    atomic_write_text,
    canonical_json_text,
    sha256_bytes,
    validate_payload,
    write_json_atomic,
)
from tests.contracts._samples import (
    sample_bundle,
    sample_manifest,
    sample_product,
    sample_report,
    sample_rule_pack,
)


def _write_fake_outputs(manifest: SuiteRenderResult, report: ComplianceReport):
    def fake_render_suite(request, *, output_dir):
        write_json_atomic(Path(output_dir) / "manifest.json", manifest.to_dict())
        return manifest

    def fake_write_reports(rep, output_dir, *, formats):
        out = Path(output_dir)
        names = []
        if ReportFormat.JSON in formats:
            write_json_atomic(out / "report.json", rep.to_dict())
            names.append("report.json")
        if ReportFormat.MARKDOWN in formats:
            atomic_write_text(out / "report.md", "# 质检报告\n")
            names.append("report.md")
        return tuple(names)

    return fake_render_suite, fake_write_reports


def _patch_boundaries(manifest: SuiteRenderResult, report: ComplianceReport):
    pack = sample_rule_pack()
    fake_render, fake_write_reports = _write_fake_outputs(manifest, report)
    raw_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    digest = sha256_bytes(raw_png)
    assets = tuple(
        EmbeddedAsset(
            artifact_id=a.artifact_id,
            mime_type="image/png",
            data_base64=__import__("base64").b64encode(raw_png).decode("ascii"),
            sha256=digest,
        )
        for a in manifest.artifacts
    )
    bundle = PreviewBundle(
        page_title="shopcard-forge 离线审图台",
        manifest=manifest,
        report=report,
        assets=assets,
    )

    def fake_write_preview(b, output_path):
        atomic_write_text(Path(output_path), "<!DOCTYPE html>\n")
        written = Path(output_path).read_bytes()
        return PreviewWriteResult(
            html_rel_path=Path(output_path).name,
            artifact_count=len(b.manifest.artifacts),
            embedded_report=b.report is not None,
            sha256_html=sha256_bytes(written),
        )

    patches = [
        patch("src.rules.api.normalize_platform", side_effect=lambda value: value if value != "pdd" else "pinduoduo"),
        patch("src.rules.api.load_rule_pack", return_value=pack),
        patch("src.renderer.api.render_suite", side_effect=fake_render),
        patch("src.checker.api.evaluate_compliance", return_value=report),
        patch("src.checker.api.write_reports", side_effect=fake_write_reports),
        patch("src.viewer.api.load_preview_bundle", return_value=bundle),
        patch("src.viewer.api.write_preview", side_effect=fake_write_preview),
    ]
    return patches, bundle


def _run_main(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class PipelineWiringTests(unittest.TestCase):
    def test_demo_full_wiring_in_temp_dir(self) -> None:
        manifest = sample_manifest(kinds=(ArtifactKind.SELLING_POINT, ArtifactKind.COLOR_MATRIX), ratios=(AspectRatio.R1_1, AspectRatio.R3_4))
        report = sample_report(manifest)
        patches, _ = _patch_boundaries(manifest, report)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "demo-out"
            with patches[0], patches[1] as load_pack, patches[2] as render_mock, patches[3] as check_mock, patches[4], patches[5], patches[6]:
                code, out, err = _run_main([
                    "demo",
                    "--out-dir",
                    str(out_dir),
                    "--seed",
                    "77",
                    "--scale",
                    "0.5",
                    "--no-svg",
                ])
            self.assertEqual(code, 0, err)
            self.assertEqual(err, "")
            summary = json.loads(out)
            self.assertTrue(summary["ok"])
            self.assertTrue(summary["gate_passed"])
            self.assertEqual(summary["artifact_count"], 4)

            snap = out_dir / "input" / "product.synthetic.json"
            self.assertTrue(snap.is_file())
            snap_data = json.loads(snap.read_text(encoding="utf-8"))
            validate_payload(snap_data, "product_spec.schema.json")
            self.assertIn("顶级", snap_data["title"])

            req = render_mock.call_args.args[0]
            self.assertEqual(req.options.seed, 77)
            self.assertEqual(req.options.scale, 0.5)
            self.assertFalse(req.options.emit_svg)
            self.assertIs(req.rule_pack, load_pack.return_value)

            check_req = check_mock.call_args.args[0]
            self.assertIs(check_req.manifest, manifest)
            self.assertIs(check_req.pack, load_pack.return_value)

            for path in out_dir.rglob("*"):
                if path.is_file():
                    self.assertFalse(any(name.endswith(".tmp") for name in [path.name]))
            # Summary file paths must all be relative POSIX paths
            for key in ("product", "manifest", "preview_html"):
                val = summary["files"][key]
                self.assertFalse(val.startswith("/"))
                self.assertNotIn(":", val)
            for rel in summary["files"]["images"]:
                self.assertNotIn(":", rel)

    def test_demo_clean_flag_and_gate_exit_5(self) -> None:
        manifest = sample_manifest()
        report = sample_report(manifest)  # score 85, passed=True at threshold 80
        self.assertEqual(report.score, 85)
        patches, _ = _patch_boundaries(manifest, report)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "clean"
            with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
                code, out, err = _run_main([
                    "demo",
                    "--out-dir",
                    str(out_dir),
                    "--clean-demo",
                    "--fail-under",
                    "90",
                ])
            self.assertEqual(code, 5)
            self.assertEqual(err, "")
            summary = json.loads(out)
            self.assertFalse(summary["gate_passed"])
            self.assertTrue(summary["passed"])
            snap_title = json.loads((out_dir / "input" / "product.synthetic.json").read_text(encoding="utf-8"))["title"]
            self.assertNotIn("顶级", snap_title)

            out_dir2 = Path(tmp) / "forbid"
            with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
                code2, out2, err2 = _run_main(["demo", "--out-dir", str(out_dir2), "--forbid-banned"])
            self.assertEqual(code2, 5)
            self.assertFalse(json.loads(out2)["gate_passed"])

    def test_demo_invalid_numeric_args_fail_before_domain_calls(self) -> None:
        for extra, expected_code in (
            (["--seed", "-1"], "INVALID_SEED"),
            (["--scale", "0.1"], "INVALID_ARGUMENT"),
            (["--color-count", "0"], "INVALID_ARGUMENT"),
            (["--fail-under", "101"], "INVALID_ARGUMENT"),
        ):
            with self.subTest(extra=extra), patch("src.rules.api.load_rule_pack") as load_pack:
                code, out, err = _run_main(["demo", *extra])
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertEqual(json.loads(err)["error"]["code"], expected_code)
                load_pack.assert_not_called()

    def test_render_canonicalizes_ratios_kinds_and_asset_root(self) -> None:
        manifest = sample_manifest(kinds=(ArtifactKind.SELLING_POINT, ArtifactKind.SKU_COMPARE), ratios=(AspectRatio.R1_1, AspectRatio.R3_4))
        pack = sample_rule_pack()
        fake_render, _ = _write_fake_outputs(manifest, sample_report(manifest))
        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            in_dir.mkdir()
            prod_path = in_dir / "product.json"
            write_json_atomic(prod_path, sample_product().to_dict())
            out_dir = Path(tmp) / "out"
            with patch("src.rules.api.normalize_platform", return_value="generic"), patch(
                "src.rules.api.load_rule_pack", return_value=pack
            ), patch("src.renderer.api.render_suite", side_effect=fake_render) as render_mock:
                code, out, err = _run_main([
                    "render",
                    "--input",
                    str(prod_path),
                    "--out-dir",
                    str(out_dir),
                    "--ratios",
                    "3:4,1:1,1:1",
                    "--kinds",
                    "sku_compare,selling_point",
                ])
            self.assertEqual(code, 0, err)
            req = render_mock.call_args.args[0]
            self.assertEqual(req.aspects, (AspectRatio.R1_1, AspectRatio.R3_4))
            self.assertEqual(req.kinds, (ArtifactKind.SELLING_POINT, ArtifactKind.SKU_COMPARE))
            self.assertEqual(req.asset_root, in_dir.resolve())
            self.assertNotIn("asset_root", req.to_dict())
            self.assertTrue((out_dir / "manifest.json").is_file())
            summary = json.loads(out)
            self.assertEqual(summary["files"]["manifest"], "manifest.json")

    def test_check_raw_stdout_modes_and_file_mode(self) -> None:
        report = sample_report()
        with patch("src.rules.api.normalize_platform", return_value="generic"), patch(
            "src.rules.api.load_rule_pack", return_value=sample_rule_pack()
        ), patch("src.checker.api.evaluate_compliance", return_value=report), patch(
            "src.checker.api.write_reports"
        ) as write_mock:
            code, out, err = _run_main(["check", "--title", "测试标题"])
            self.assertEqual(code, 0)
            self.assertEqual(err, "")
            self.assertEqual(out, canonical_json_text(report.to_dict()))
            write_mock.assert_not_called()

        with patch("src.rules.api.normalize_platform", return_value="generic"), patch(
            "src.rules.api.load_rule_pack", return_value=sample_rule_pack()
        ), patch("src.checker.api.evaluate_compliance", return_value=report), patch(
            "src.checker.api.render_markdown_report", return_value="# 体检报告\n"
        ):
            code, out, _ = _run_main(["check", "--title", "测试标题", "--format", "markdown"])
            self.assertEqual(code, 0)
            self.assertEqual(out, "# 体检报告\n")

        with tempfile.TemporaryDirectory() as tmp:
            fake_write = _write_fake_outputs(sample_manifest(), report)[1]
            with patch("src.rules.api.normalize_platform", return_value="generic"), patch(
                "src.rules.api.load_rule_pack", return_value=sample_rule_pack()
            ), patch("src.checker.api.evaluate_compliance", return_value=report) as check_mock, patch(
                "src.checker.api.lock_length_from_original", return_value=11
            ), patch("src.checker.api.write_reports", side_effect=fake_write):
                code, out, err = _run_main([
                    "check",
                    "--input",
                    str(self._write_product_file(tmp)),
                    "--original-title",
                    "原始标题",
                    "--keywords",
                    "杯,水杯,,杯",
                    "--out-dir",
                    str(Path(tmp) / "reports"),
                    "--format",
                    "json",
                ])
            self.assertEqual(code, 0, err)
            summary = json.loads(out)
            self.assertEqual(summary["files"], ["report.json"])
            req = check_mock.call_args.args[0]
            self.assertEqual(req.lock_length, 11)
            self.assertEqual(req.keywords, ("杯", "水杯"))
            self.assertTrue((Path(tmp) / "reports" / "report.json").is_file())

    @staticmethod
    def _write_product_file(tmp: str) -> Path:
        path = Path(tmp) / "product.json"
        write_json_atomic(path, sample_product().to_dict())
        return path

    def test_check_bad_manifest_maps_to_manifest_invalid_exit_3(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_manifest = Path(tmp) / "manifest.json"
            bad_manifest.write_text('{"broken": true}', encoding="utf-8")
            with patch("src.rules.api.normalize_platform", return_value="generic"), patch(
                "src.rules.api.load_rule_pack", return_value=sample_rule_pack()
            ):
                code, out, err = _run_main(["check", "--title", "测试", "--manifest", str(bad_manifest)])
            self.assertEqual(code, 3)
            self.assertEqual(out, "")
            self.assertEqual(json.loads(err)["error"]["code"], "MANIFEST_INVALID")

    def test_preview_sibling_report_and_explicit_out(self) -> None:
        bundle = sample_bundle()
        with tempfile.TemporaryDirectory() as tmp:
            mdir = Path(tmp)
            manifest_path = mdir / "manifest.json"
            manifest_path.write_text("{}", encoding="utf-8")
            report_path = mdir / "report.json"
            report_path.write_text("{}", encoding="utf-8")
            expected_out = mdir / "custom.html"

            def fake_write(b, output_path):
                atomic_write_text(Path(output_path), "<!DOCTYPE html>\n")
                return PreviewWriteResult(
                    html_rel_path=Path(output_path).name,
                    artifact_count=len(b.manifest.artifacts),
                    embedded_report=True,
                    sha256_html=sha256_bytes(Path(output_path).read_bytes()),
                )

            with patch("src.viewer.api.load_preview_bundle", return_value=bundle) as load_mock, patch(
                "src.viewer.api.write_preview", side_effect=fake_write
            ) as write_mock:
                code, out, err = _run_main([
                    "preview",
                    "--manifest",
                    str(manifest_path),
                    "--out",
                    str(expected_out),
                ])
            self.assertEqual(code, 0, err)
            self.assertEqual(load_mock.call_args.kwargs["report_path"], report_path)
            self.assertEqual(write_mock.call_args.args[1], expected_out)
            summary = json.loads(out)
            self.assertEqual(summary["html_rel_path"], "custom.html")
            self.assertTrue(summary["embedded_report"])
            self.assertTrue(expected_out.is_file())

            report_path.unlink()
            with patch("src.viewer.api.load_preview_bundle", return_value=bundle) as load_mock2, patch(
                "src.viewer.api.write_preview", side_effect=fake_write
            ):
                code2, _, _ = _run_main(["preview", "--manifest", str(manifest_path)])
            self.assertEqual(code2, 0)
            self.assertIsNone(load_mock2.call_args.kwargs["report_path"])
            self.assertTrue((mdir / "preview.html").is_file())


if __name__ == "__main__":
    unittest.main()

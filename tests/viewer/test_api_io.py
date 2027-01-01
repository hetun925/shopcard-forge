from __future__ import annotations

import base64
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.contracts import (
    ErrorCode,
    ForgeError,
    PreviewBundle,
    PreviewWriteResult,
    sha256_bytes,
    validate_payload,
)
from src.contracts.io import write_json_atomic
from src.contracts.paths import safe_join
from src.viewer.api import DEFAULT_PAGE_TITLE, build_preview_html, load_preview_bundle, write_preview
from tests.viewer._helpers import load_xss_payloads, make_rich_bundle, make_disk_manifest_and_report

DATA_BLOCK_RE = re.compile(r'<script id="scf-data" type="application/json">(.*?)</script>', re.DOTALL)


def _load_data_block(html: str) -> dict:
    match = DATA_BLOCK_RE.search(html)
    if match is None:
        raise AssertionError("scf-data block missing")
    data = json.loads(match.group(1))
    validate_payload(data, "preview_bundle.schema.json")
    return data


class LoadPreviewBundleTests(unittest.TestCase):
    def test_end_to_end_with_real_pngs_and_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path, report_path, manifest, report = make_disk_manifest_and_report(root)

            bundle = load_preview_bundle(manifest_path, report_path=report_path)
            self.assertIsInstance(bundle, PreviewBundle)
            self.assertEqual(bundle.page_title, DEFAULT_PAGE_TITLE)
            self.assertIsNotNone(bundle.report)
            self.assertEqual(bundle.report.to_dict(), report.to_dict())
            self.assertEqual(bundle.manifest.to_dict(), manifest.to_dict())
            self.assertEqual(
                tuple(a.artifact_id for a in bundle.assets),
                tuple(a.artifact_id for a in manifest.artifacts),
            )
            for asset, art in zip(bundle.assets, manifest.artifacts):
                raw = (root / art.png_rel_path).read_bytes()
                self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertEqual(base64.b64decode(asset.data_base64.encode("ascii")), raw)
                self.assertEqual(asset.sha256, sha256_bytes(raw))
            validate_payload(bundle.to_dict(), "preview_bundle.schema.json")

            custom = load_preview_bundle(manifest_path, report_path=report_path, page_title="自定义审图页")
            self.assertEqual(custom.page_title, "自定义审图页")

            result = write_preview(bundle, root / "out" / "nested" / "preview.html")
            self.assertIsInstance(result, PreviewWriteResult)
            out_path = root / "out" / "nested" / "preview.html"
            self.assertTrue(out_path.is_file())
            self.assertEqual(result.html_rel_path, "preview.html")
            self.assertEqual(result.artifact_count, 2)
            self.assertTrue(result.embedded_report)
            self.assertEqual(result.sha256_html, sha256_bytes(out_path.read_bytes()))

            raw_html = out_path.read_bytes()
            html = raw_html.decode("utf-8")
            self.assertEqual(raw_html, html.encode("utf-8"))
            self.assertNotIn("\r", html)
            self.assertNotIn(str(root), html)
            self.assertNotIn(root.as_posix(), html)
            for asset in bundle.assets:
                # Each base64 PNG appears once inside embedded JSON; JS prepends data URI at runtime.
                self.assertEqual(html.count(asset.data_base64), 1)
                self.assertIn(asset.artifact_id, html)
            self.assertIn("data:image/png;base64,", html)

    def test_report_none_does_not_auto_read_sibling_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path, report_path, _manifest, _report = make_disk_manifest_and_report(root)
            self.assertTrue(report_path.is_file())
            self.assertEqual((manifest_path.parent / "report.json").name, "report.json")

            bundle = load_preview_bundle(manifest_path, report_path=None)
            self.assertIsNone(bundle.report)
            self.assertEqual(bundle.page_title, DEFAULT_PAGE_TITLE)
            result = write_preview(bundle, root / "no_report_preview.html")
            self.assertFalse(result.embedded_report)
            html = (root / "no_report_preview.html").read_text(encoding="utf-8")
            embedded = _load_data_block(html)
            self.assertIsNone(embedded["report"])
            self.assertIn("No compliance report attached", html)
            self.assertEqual(len(embedded["assets"]), 2)

    def test_explicit_missing_report_and_manifest_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path, _report_path, _m, _r = make_disk_manifest_and_report(root)

            with self.assertRaises(ForgeError) as ctx_missing_manifest:
                load_preview_bundle(root / "missing_manifest.json")
            self.assertEqual(ctx_missing_manifest.exception.code, ErrorCode.INPUT_NOT_FOUND)
            self.assertEqual(ctx_missing_manifest.exception.exit_code, 3)

            with self.assertRaises(ForgeError) as ctx_missing_report:
                load_preview_bundle(manifest_path, report_path=root / "does_not_exist_report.json")
            self.assertEqual(ctx_missing_report.exception.code, ErrorCode.INPUT_NOT_FOUND)
            self.assertEqual(ctx_missing_report.exception.exit_code, 3)
            # Must not silently fall back to existing sibling report.json.
            self.assertTrue((root / "report.json").is_file())

    def test_invalid_manifest_json_and_schema_wrapped_without_absolute_paths(self) -> None:
        bad_payloads = [
            b"{not valid json",
            b"",
            b"\xff\xfe\x80bad-utf8",
            b"[1, 2, 3]",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path, _report_path, manifest, _r = make_disk_manifest_and_report(root)

            for raw in bad_payloads:
                with self.subTest(raw=raw[:16]):
                    manifest_path.write_bytes(raw)
                    with self.assertRaises(ForgeError) as ctx:
                        load_preview_bundle(manifest_path)
                    err = ctx.exception
                    self.assertEqual(err.code, ErrorCode.MANIFEST_INVALID)
                    self.assertEqual(err.exit_code, 3)
                    self.assertEqual(err.details.get("filename"), "manifest.json")
                    self.assertNotIn(str(root), err.message)
                    self.assertNotIn(str(root), json.dumps(err.details, ensure_ascii=False))
                    self.assertNotIn(root.as_posix(), json.dumps(err.details, ensure_ascii=False))

            base_dict = manifest.to_dict()
            out_of_order = dict(base_dict)
            arts = list(base_dict["artifacts"])
            out_of_order["artifacts"] = [arts[1], arts[0]]
            bad_platform = dict(base_dict, platform="INVALID UPPER")
            extra_field = dict(base_dict, unexpected_extra_field=1)
            schema_variants = [{}, bad_platform, extra_field, out_of_order]

            for payload in schema_variants:
                with self.subTest(keys=sorted(payload.keys())[:3]):
                    write_json_atomic(manifest_path, payload)
                    with self.assertRaises(ForgeError) as ctx:
                        load_preview_bundle(manifest_path)
                    self.assertEqual(ctx.exception.code, ErrorCode.MANIFEST_INVALID)
                    self.assertEqual(ctx.exception.exit_code, 3)
                    self.assertNotIn(str(root), json.dumps(ctx.exception.details, ensure_ascii=False))

    def test_invalid_report_wrapped_as_manifest_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path, report_path, _manifest, _report = make_disk_manifest_and_report(root)

            report_path.write_text("{broken json", encoding="utf-8")
            with self.assertRaises(ForgeError) as ctx_json:
                load_preview_bundle(manifest_path, report_path=report_path)
            self.assertEqual(ctx_json.exception.code, ErrorCode.MANIFEST_INVALID)
            self.assertEqual(ctx_json.exception.exit_code, 3)

            report_path.write_bytes(b"\x80\xff\xfe")
            with self.assertRaises(ForgeError) as ctx_utf8:
                load_preview_bundle(manifest_path, report_path=report_path)
            self.assertEqual(ctx_utf8.exception.code, ErrorCode.MANIFEST_INVALID)

            bad_reports = [
                {"score": 101},
                {"grade": "Z"},
                {"unknown_prop": True},
            ]
            # Reconstruct from a fresh fixture because report.json was overwritten above.
            _mp2, _rp2, _man2, rep2 = make_disk_manifest_and_report(root / "second")
            valid = rep2.to_dict()
            for patch in bad_reports:
                with self.subTest(patch=patch):
                    data = dict(valid)
                    data.update(patch)
                    write_json_atomic(report_path, data)
                    with self.assertRaises(ForgeError) as ctx:
                        load_preview_bundle(manifest_path, report_path=report_path)
                    self.assertEqual(ctx.exception.code, ErrorCode.MANIFEST_INVALID)
                    self.assertEqual(ctx.exception.exit_code, 3)
                    self.assertEqual(ctx.exception.details.get("filename"), "report.json")

    def test_page_title_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest_path, report_path, _m, _r = make_disk_manifest_and_report(Path(tmp))
            for bad in ("", "   ", "\t\n ", 123, True, "x" * 121):
                with self.subTest(bad=bad):
                    with self.assertRaises(ForgeError) as ctx:
                        load_preview_bundle(manifest_path, report_path=report_path, page_title=bad)  # type: ignore[arg-type]
                    self.assertEqual(ctx.exception.code, ErrorCode.INVALID_ARGUMENT)
                    self.assertEqual(ctx.exception.exit_code, 2)

    def test_png_tamper_sha_mismatch_and_magic_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path, report_path, manifest, _r = make_disk_manifest_and_report(root)
            first_art = manifest.artifacts[0]
            png_path = root / first_art.png_rel_path
            original_bytes = png_path.read_bytes()

            tampered = bytearray(original_bytes)
            tampered[len(tampered) // 2] ^= 0xFF
            self.assertEqual(bytes(tampered[:8]), b"\x89PNG\r\n\x1a\n")
            png_path.write_bytes(bytes(tampered))
            with self.assertRaises(ForgeError) as ctx_tamper:
                load_preview_bundle(manifest_path, report_path=report_path)
            self.assertEqual(ctx_tamper.exception.code, ErrorCode.MANIFEST_INVALID)
            self.assertEqual(ctx_tamper.exception.exit_code, 3)

            # Non-PNG bytes with matching manifest sha isolates the magic-byte check.
            fake_bytes = b"THIS_IS_NOT_A_PNG_BUT_SHA_MATCHES" + bytes(range(32))
            png_path.write_bytes(fake_bytes)
            manifest_data = manifest.to_dict()
            manifest_data["artifacts"][0]["sha256_png"] = sha256_bytes(fake_bytes)
            write_json_atomic(manifest_path, manifest_data)
            with self.assertRaises(ForgeError) as ctx_magic:
                load_preview_bundle(manifest_path, report_path=report_path)
            self.assertEqual(ctx_magic.exception.code, ErrorCode.MANIFEST_INVALID)
            self.assertEqual(ctx_magic.exception.exit_code, 3)

    def test_missing_png_and_safe_join_confinement(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path, report_path, manifest, _r = make_disk_manifest_and_report(root)
            first_art = manifest.artifacts[0]
            png_path = root / first_art.png_rel_path

            with mock.patch("src.viewer.api.safe_join", wraps=safe_join) as spy:
                bundle = load_preview_bundle(manifest_path, report_path=report_path)
            self.assertEqual(len(bundle.assets), len(manifest.artifacts))
            self.assertEqual(spy.call_count, len(manifest.artifacts))
            for call, art in zip(spy.call_args_list, manifest.artifacts):
                args, kwargs = call
                self.assertEqual(Path(args[0]), manifest_path.resolve().parent)
                self.assertEqual(args[1], art.png_rel_path)
                self.assertEqual(kwargs, {"must_exist": True})

            png_path.unlink()
            with self.assertRaises(ForgeError) as ctx_missing:
                load_preview_bundle(manifest_path, report_path=report_path)
            self.assertEqual(ctx_missing.exception.code, ErrorCode.INPUT_NOT_FOUND)
            self.assertEqual(ctx_missing.exception.exit_code, 3)

    def test_symlink_escape_rejected_when_symlink_supported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "bundle"
            outside = base / "outside"
            manifest_path, report_path, manifest, _r = make_disk_manifest_and_report(root)
            outside.mkdir()
            external_png = outside / "secret.png"
            external_png.write_bytes((root / manifest.artifacts[0].png_rel_path).read_bytes())

            link_path = root / manifest.artifacts[0].png_rel_path
            link_path.unlink()
            try:
                os.symlink(str(external_png), str(link_path))
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlink creation not permitted: {type(exc).__name__}")

            with self.assertRaises(ForgeError) as ctx:
                load_preview_bundle(manifest_path, report_path=report_path)
            self.assertIn(ctx.exception.code, (ErrorCode.INVALID_PATH, ErrorCode.MANIFEST_INVALID))
            self.assertEqual(ctx.exception.exit_code, 3)


class WritePreviewTests(unittest.TestCase):
    def test_deterministic_bytes_across_directories_and_atomic_overwrite(self) -> None:
        bundle = make_rich_bundle()
        html = build_preview_html(bundle)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dir_a = root / "a"
            dir_b = root / "b"
            dir_b.mkdir(parents=True)
            (dir_a / "preview.html").parent.mkdir(parents=True)
            (dir_a / "preview.html").write_text("stale content", encoding="utf-8")

            res_a = write_preview(bundle, dir_a / "preview.html")
            res_b = write_preview(bundle, dir_b / "preview.html")
            self.assertEqual(res_a, res_b)
            bytes_a = (dir_a / "preview.html").read_bytes()
            bytes_b = (dir_b / "preview.html").read_bytes()
            self.assertEqual(bytes_a, bytes_b)
            self.assertEqual(bytes_a, html.encode("utf-8"))
            self.assertEqual(sorted(p.name for p in dir_a.iterdir()), ["preview.html"])
            self.assertEqual(sorted(p.name for p in dir_b.iterdir()), ["preview.html"])

    def test_failed_build_leaves_existing_output_untouched(self) -> None:
        bundle = make_rich_bundle()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "preview.html"
            target.write_bytes(b"KEEP_EXISTING_BYTES")
            with mock.patch("src.viewer.api.build_preview_html", side_effect=ValueError("boom")):
                with self.assertRaises(ValueError):
                    write_preview(bundle, target)
            self.assertEqual(target.read_bytes(), b"KEEP_EXISTING_BYTES")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["preview.html"])

    def test_output_with_xss_bundle_is_safe_on_disk(self) -> None:
        import dataclasses

        payload = load_xss_payloads()[0]
        bundle = dataclasses.replace(make_rich_bundle(), page_title=payload)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "custom-name.html"
            result = write_preview(bundle, out)
            self.assertEqual(result.html_rel_path, "custom-name.html")
            raw = out.read_bytes()
            self.assertEqual(sha256_bytes(raw), result.sha256_html)
            text = raw.decode("utf-8")
            self.assertEqual(text.lower().count("<script"), 2)
            self.assertEqual(text.lower().count("</script>"), 2)
            self.assertEqual(_load_data_block(text)["page_title"], payload)


if __name__ == "__main__":
    unittest.main()

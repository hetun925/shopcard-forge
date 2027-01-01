from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.skill_docs._fixtures import REPO_ROOT, codes_of, template_zips_dir
from tools.package_validator.api import (
    BuildResult,
    BuiltPackage,
    build_packages,
    validate_skill,
    validate_zip,
)

SKILL_NAME = "hetun-shopcard-forge"
MAKER_NAME = "hetun-shopcard-maker"
TEAM_NAME = "hetun-shopcard-team"
EXPECTED_ZIPS = sorted(f"{n}.zip" for n in (SKILL_NAME, MAKER_NAME, TEAM_NAME))


def _safe_extract(zip_path: Path, dest: Path) -> None:
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            name = info.filename
            assert not name.startswith("/") and "\\" not in name and ":" not in name, name
            assert ".." not in name.split("/"), name
        zf.extractall(dest)


def _rewrite_zip(zip_path: Path, entries: list[tuple[str, bytes]]) -> None:
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for arcname, data in entries:
            info = zipfile.ZipInfo("placeholder.bin", date_time=(1980, 1, 1, 0, 0, 0))
            # Assign after __init__ so Windows ZipInfo(os.sep replacement) cannot rewrite '\\' entries.
            info.filename = arcname
            info.orig_filename = arcname
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def _read_entries(zip_path: Path) -> list[tuple[str, bytes]]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        return [(info.filename, zf.read(info)) for info in zf.infolist()]


class BuildAndZipPositiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_obj = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp_obj.name)
        self.addCleanup(self._tmp_obj.cleanup)

    def test_build_packages_positive_structure_and_clean_output_dir(self) -> None:
        out_dir = self.tmp / "deliverables"
        result = build_packages(REPO_ROOT, out_dir)
        self.assertIsInstance(result, BuildResult)
        self.assertTrue(result.ok)
        self.assertEqual(result.output_dir_name, "deliverables")
        self.assertEqual(len(result.packages), 3)
        self.assertEqual(len(result.reports), 6)
        self.assertTrue(all(r.valid for r in result.reports), [(r.target, [(f.code, f.message) for f in r.errors]) for r in result.reports if not r.valid])
        self.assertEqual(result.ok, bool(result.packages) and all(p.valid for p in result.packages))
        self.assertEqual(sorted(p.name for p in out_dir.iterdir()), EXPECTED_ZIPS, "output_dir must hold only the 3 zip deliverables")

        names = [p.name for p in result.packages]
        self.assertEqual(set(names), {SKILL_NAME, MAKER_NAME, TEAM_NAME})
        for pkg in result.packages:
            self.assertIsInstance(pkg, BuiltPackage)
            self.assertEqual(pkg.zip_rel_path, f"{pkg.name}.zip")
            zp = out_dir / pkg.zip_rel_path
            self.assertTrue(zp.is_file())
            data = zp.read_bytes()
            self.assertEqual(pkg.size_bytes, len(data))
            self.assertEqual(pkg.sha256, hashlib.sha256(data).hexdigest())
            self.assertTrue(pkg.valid)
            self.assertEqual(Path(pkg.zip_rel_path).name, pkg.zip_rel_path)

    def test_codebuddy_compat_mirror_only_when_enabled(self) -> None:
        out_default = self.tmp / "default"
        res_default = build_packages(REPO_ROOT, out_default, codebuddy_compat=False)
        self.assertTrue(res_default.ok)
        for name in (MAKER_NAME, TEAM_NAME):
            with zipfile.ZipFile(out_default / f"{name}.zip") as zf:
                cb_name = f"{name}/.codebuddy-plugin/plugin.json"
                self.assertNotIn(cb_name, zf.namelist())

        out_cb = self.tmp / "compat"
        res_cb = build_packages(REPO_ROOT, out_cb, codebuddy_compat=True)
        self.assertTrue(res_cb.ok)
        self.assertTrue(all(r.valid for r in res_cb.reports))
        for name in (MAKER_NAME, TEAM_NAME):
            with zipfile.ZipFile(out_cb / f"{name}.zip") as zf:
                cb_name = f"{name}/.codebuddy-plugin/plugin.json"
                wb_name = f"{name}/.workbuddy-plugin/plugin.json"
                self.assertIn(cb_name, zf.namelist())
                self.assertEqual(zf.read(cb_name), zf.read(wb_name))

        # Source experts must never gain .codebuddy-plugin from builds.
        for name in (MAKER_NAME, TEAM_NAME):
            self.assertFalse((REPO_ROOT / "experts" / name / ".codebuddy-plugin").exists())

    def test_zip_reproducible_and_required_layout(self) -> None:
        out1 = self.tmp / "build-one"
        out2 = self.tmp / "build-two"
        r1 = build_packages(REPO_ROOT, out1)
        r2 = build_packages(REPO_ROOT, out2)
        self.assertTrue(r1.ok and r2.ok)
        for name in (SKILL_NAME, MAKER_NAME, TEAM_NAME):
            b1 = (out1 / f"{name}.zip").read_bytes()
            b2 = (out2 / f"{name}.zip").read_bytes()
            self.assertEqual(hashlib.sha256(b1).hexdigest(), hashlib.sha256(b2).hexdigest(), name)
            self.assertEqual(b1, b2)
            with zipfile.ZipFile(out1 / f"{name}.zip") as zf:
                infos = zf.infolist()
                arcnames = [i.filename for i in infos]
                self.assertEqual(arcnames, sorted(arcnames))
                for info in infos:
                    self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr, 0o100644 << 16)
                    self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)
                    self.assertTrue(info.filename.startswith(f"{name}/"))
                    self.assertNotIn("__pycache__", info.filename)
                    self.assertFalse(info.filename.endswith(".pyc"))

        with zipfile.ZipFile(out1 / f"{SKILL_NAME}.zip") as zf:
            names = set(zf.namelist())
            self.assertIn(f"{SKILL_NAME}/SKILL.md", names)
            self.assertIn(f"{SKILL_NAME}/scripts/run_forge.py", names)
            self.assertIn(f"{SKILL_NAME}/src/cli.py", names)
            self.assertIn(f"{SKILL_NAME}/references/cli-contract.md", names)

        for expert in (MAKER_NAME, TEAM_NAME):
            with zipfile.ZipFile(out1 / f"{expert}.zip") as zf:
                names = set(zf.namelist())
                self.assertIn(f"{expert}/.workbuddy-plugin/plugin.json", names)
                self.assertIn(f"{expert}/skills/hetun-shopcard-forge/SKILL.md", names)
                self.assertIn(f"{expert}/skills/hetun-shopcard-forge/scripts/run_forge.py", names)
                self.assertIn(f"{expert}/skills/hetun-shopcard-forge/src/cli.py", names)

    def test_unzip_and_run_skill_standalone_and_from_team_expert(self) -> None:
        zdir = template_zips_dir()
        cwd_dir = self.tmp / "unrelated-cwd"
        cwd_dir.mkdir()

        # Standalone skill zip.
        skill_extract = self.tmp / "skill-extract"
        skill_extract.mkdir()
        _safe_extract(zdir / f"{SKILL_NAME}.zip", skill_extract)
        extracted_skill = skill_extract / SKILL_NAME
        # Validate embedded files BEFORE running python (running python creates __pycache__ under extracted src).
        pre_check = validate_skill(extracted_skill)
        self.assertTrue(pre_check.valid, [(f.code, f.message) for f in pre_check.errors])
        script = extracted_skill / "scripts" / "run_forge.py"
        proc = subprocess.run(
            [sys.executable, str(script), "--help"],
            cwd=str(cwd_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for sub in ("demo", "render", "check", "preview"):
            self.assertIn(sub, proc.stdout)
        ver = subprocess.run(
            [sys.executable, str(script), "--version"],
            cwd=str(cwd_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        self.assertEqual(ver.returncode, 0, ver.stderr)
        self.assertIn("shopcard-forge 0.1.0", ver.stdout)

        # Team expert zip embedded skill.
        team_extract = self.tmp / "team-extract"
        team_extract.mkdir()
        _safe_extract(zdir / f"{TEAM_NAME}.zip", team_extract)
        embedded_skill = team_extract / TEAM_NAME / "skills" / SKILL_NAME
        self.assertTrue((embedded_skill / "SKILL.md").is_file())
        self.assertTrue(validate_skill(embedded_skill).valid)
        embedded_script = embedded_skill / "scripts" / "run_forge.py"
        proc2 = subprocess.run(
            [sys.executable, str(embedded_script), "--help"],
            cwd=str(cwd_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        for sub in ("demo", "render", "check", "preview"):
            self.assertIn(sub, proc2.stdout)
        proc2v = subprocess.run(
            [sys.executable, str(embedded_script), "--version"],
            cwd=str(cwd_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        self.assertEqual(proc2v.returncode, 0, proc2v.stderr)
        self.assertIn("shopcard-forge 0.1.0", proc2v.stdout)


class ZipNegativeAndTamperTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_obj = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp_obj.name)
        self.addCleanup(self._tmp_obj.cleanup)
        self.src_parent = self.tmp / "source-parent"
        self.src_parent.mkdir()
        self.base_zip = template_zips_dir() / f"{SKILL_NAME}.zip"
        _safe_extract(self.base_zip, self.src_parent)
        self.source_dir = self.src_parent / SKILL_NAME
        base_report = validate_zip(self.base_zip, source_dir=self.source_dir)
        self.assertTrue(base_report.valid, [(f.code, f.message) for f in base_report.errors])

    def test_missing_zip_missing_source_and_bad_zip_bytes(self) -> None:
        r_missing = validate_zip(self.tmp / "missing.zip", source_dir=self.source_dir)
        self.assertFalse(r_missing.valid)
        self.assertIn("ZIP_NOT_FOUND", codes_of(r_missing))

        r_src = validate_zip(self.base_zip, source_dir=self.tmp / "missing-src")
        self.assertFalse(r_src.valid)
        self.assertIn("SOURCE_NOT_FOUND", codes_of(r_src))

        bad_zip = self.tmp / "corrupt.zip"
        bad_zip.write_bytes(b"this is definitely not a zip archive")
        r_bad = validate_zip(bad_zip, source_dir=self.source_dir)
        self.assertFalse(r_bad.valid)
        self.assertIn("ZIP_INVALID", codes_of(r_bad))

    def test_extra_missing_and_unsafe_or_wrong_prefix_entries(self) -> None:
        base_entries = _read_entries(self.base_zip)

        # Extra file
        z_extra = self.tmp / "extra.zip"
        _rewrite_zip(z_extra, base_entries + [(f"{SKILL_NAME}/unexpected-extra.txt", b"extra\n")])
        r_extra = validate_zip(z_extra, source_dir=self.source_dir)
        self.assertFalse(r_extra.valid)
        self.assertIn("ZIP_FILE_SET_MISMATCH", codes_of(r_extra))

        # Missing one file (drop first non-core file entry)
        drop_name = f"{SKILL_NAME}/references/workflow.md"
        z_missing = self.tmp / "missing-one.zip"
        _rewrite_zip(z_missing, [(n, b) for n, b in base_entries if n != drop_name])
        r_missing = validate_zip(z_missing, source_dir=self.source_dir)
        self.assertFalse(r_missing.valid)
        self.assertIn("ZIP_FILE_SET_MISMATCH", codes_of(r_missing))

        # Parent traversal entry ../x.txt
        z_parent = self.tmp / "parent.zip"
        _rewrite_zip(z_parent, base_entries + [("../x.txt", b"bad\n")])
        r_parent = validate_zip(z_parent, source_dir=self.source_dir)
        self.assertFalse(r_parent.valid)
        self.assertIn("ZIP_ENTRY_NAME_INVALID", codes_of(r_parent))

        # Backslash entry name and colon entry name
        z_back = self.tmp / "backslash.zip"
        back_entry_name = f"{SKILL_NAME}" + chr(92) + "evil.txt"
        _rewrite_zip(z_back, base_entries + [(back_entry_name, b"bad\n")])
        with zipfile.ZipFile(z_back, "r") as zf:
            raw_names = [i.orig_filename for i in zf.infolist()]
            self.assertIn(back_entry_name, raw_names, "test fixture must preserve literal backslash in ZIP header")
        r_back = validate_zip(z_back, source_dir=self.source_dir)
        self.assertFalse(r_back.valid)
        self.assertIn("ZIP_ENTRY_NAME_INVALID", codes_of(r_back))

        colon_name = SKILL_NAME + "/" + "drive" + ":" + "ads.txt"
        z_colon = self.tmp / "colon.zip"
        _rewrite_zip(z_colon, base_entries + [(colon_name, b"bad\n")])
        r_colon = validate_zip(z_colon, source_dir=self.source_dir)
        self.assertFalse(r_colon.valid)
        self.assertIn("ZIP_ENTRY_NAME_INVALID", codes_of(r_colon))

        # Leading slash entry
        z_abs = self.tmp / "leading-slash.zip"
        _rewrite_zip(z_abs, base_entries + [("/abs-entry.txt", b"bad\n")])
        self.assertFalse(validate_zip(z_abs, source_dir=self.source_dir).valid)

        # Duplicate entry name
        import warnings

        first_arc, first_data = base_entries[0]
        z_dup = self.tmp / "dup.zip"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            _rewrite_zip(z_dup, base_entries + [(first_arc, first_data)])
        r_dup = validate_zip(z_dup, source_dir=self.source_dir)
        self.assertFalse(r_dup.valid)
        self.assertIn("ZIP_FILE_SET_MISMATCH", codes_of(r_dup))

        # Wrong top-level directory prefix
        z_prefix = self.tmp / "wrong-prefix.zip"
        renamed = []
        for arc, data in base_entries:
            rel = arc[len(SKILL_NAME) + 1 :]
            renamed.append((f"wrong-top/{rel}", data))
        _rewrite_zip(z_prefix, renamed)
        r_prefix = validate_zip(z_prefix, source_dir=self.source_dir)
        self.assertFalse(r_prefix.valid)
        self.assertIn("ZIP_TOP_LEVEL_MISMATCH", codes_of(r_prefix))

    def test_crc_corruption_in_compressed_data_does_not_raise(self) -> None:
        # Copy zip to an isolated name so source bytes and zip bytes diverge only by tampering.
        tampered_path = self.tmp / "tampered-crc.zip"
        raw = bytearray(self.base_zip.read_bytes())
        with zipfile.ZipFile(self.base_zip, "r") as zf:
            target = next(i for i in zf.infolist() if i.filename == f"{SKILL_NAME}/SKILL.md" and i.file_size > 100)
        data_offset = target.header_offset + 30 + len(target.filename.encode()) + len(target.extra)
        raw[data_offset] ^= 0xFF
        tampered_path.write_bytes(bytes(raw))

        # Must not raise any exception; must return valid=False with ZIP_CRC_MISMATCH.
        report = validate_zip(tampered_path, source_dir=self.source_dir)
        self.assertFalse(report.valid)
        self.assertIn("ZIP_CRC_MISMATCH", codes_of(report))
        # No ZIP_BYTES_DIFFER false-pairing needed on the failed read entry, and no local abs paths leaked.
        serialized = json.dumps(report.to_dict(), ensure_ascii=False)
        self.assertNotIn(str(self.tmp), serialized)
        for f in report.errors:
            self.assertFalse(f.path.startswith("/"))
            self.assertNotIn("..", f.path.split("/"))

    def test_valid_crc_but_different_bytes_detected_by_byte_compare(self) -> None:
        diff_zip = self.tmp / "different-bytes-valid-crc.zip"
        target_name = f"{SKILL_NAME}/references/workflow.md"
        entries: list[tuple[str, bytes]] = []
        changed = False
        for name, data in _read_entries(self.base_zip):
            if name == target_name:
                new_data = b"X" + data[1:] if data[:1] != b"X" else b"Y" + data[1:]
                assert new_data != data and len(new_data) == len(data)
                entries.append((name, new_data))
                changed = True
            else:
                entries.append((name, data))
        self.assertTrue(changed)
        _rewrite_zip(diff_zip, entries)

        # Sanity check: zipfile itself reads it cleanly and CRC is valid.
        with zipfile.ZipFile(diff_zip, "r") as zf:
            self.assertIsNone(zf.testzip(), "rebuilt zip must have fully valid CRCs")

        report = validate_zip(diff_zip, source_dir=self.source_dir)
        self.assertFalse(report.valid)
        self.assertIn("ZIP_BYTES_DIFFER", codes_of(report))
        self.assertNotIn("ZIP_CRC_MISMATCH", codes_of(report))
        self.assertNotIn("ZIP_FILE_SET_MISMATCH", codes_of(report))
        diff_paths = [f.path for f in report.errors if f.code == "ZIP_BYTES_DIFFER"]
        self.assertIn("references/workflow.md", diff_paths)

    def test_validate_zip_api_type_errors_raise_forge_error(self) -> None:
        from src.contracts.errors import ForgeError

        with self.assertRaises(ForgeError):
            validate_zip(str(self.base_zip), source_dir=self.source_dir)  # type: ignore[arg-type]
        with self.assertRaises(ForgeError):
            validate_zip(self.base_zip, source_dir=None)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()

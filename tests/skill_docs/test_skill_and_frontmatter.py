from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.package_validator.api import validate_skill
from tools.package_validator.frontmatter import FrontmatterError, parse_frontmatter

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_SKILL = REPO_ROOT / "skills" / "hetun-shopcard-forge"


def _codes(report) -> set[str]:
    return {item.code for item in report.errors}


def _write_skill_text(skill_dir: Path, text: str) -> None:
    (skill_dir / "SKILL.md").write_bytes(text.encode("utf-8"))


class FrontmatterParserTests(unittest.TestCase):
    def test_full_supported_subset_parses(self) -> None:
        text = (
            "---\n"
            'name: "demo-skill"\n'
            'description: "Has a colon: and hash # and quote \\" inside"\n'
            'version: "0.1.0"\n'
            "enabled: true\n"
            "disabled: false\n"
            "maxTurns: 80\n"
            "ratio: 1.5 note\n"
            'skills: ["a", "b"]\n'
            "displayName:\n"
            '  en: "English"\n'
            '  zh: "中文"\n'
            "meta:\n"
            "  inner:\n"
            '    en: "Deep value"\n'
            "examples:\n"
            '  - "first example"\n'
            '  - "second: with colon"\n'
            "---\n"
            "# Body\n"
            "text\n"
        )
        doc = parse_frontmatter(text)
        self.assertEqual(doc.data["name"], "demo-skill")
        self.assertEqual(doc.data["description"], 'Has a colon: and hash # and quote " inside')
        self.assertIs(doc.data["enabled"], True)
        self.assertIs(doc.data["disabled"], False)
        self.assertEqual(doc.data["maxTurns"], 80)
        self.assertEqual(doc.data["ratio"], "1.5 note")
        self.assertEqual(doc.data["skills"], ["a", "b"])
        self.assertEqual(doc.data["displayName"], {"en": "English", "zh": "中文"})
        self.assertEqual(doc.data["meta"], {"inner": {"en": "Deep value"}})
        self.assertEqual(doc.data["examples"], ["first example", "second: with colon"])
        self.assertEqual(doc.body, "# Body\ntext\n")

    def test_strict_rejections_with_location(self) -> None:
        bad_bodies = [
            "name:hetun-x",
            "name:  double-space",
            "description: a: b",
            "description: unquoted # comment",
            "description: 'single quoted'",
            "description: |",
            "description: >",
            'description: "bad \\q escape"',
            "description: trailing-space ",
            "meta:\n  inner:\n    deeper:\n      x: 1",
            "displayName:\n   en: three-spaces",
            'name: "dup"\nname: "second"',
            "",
            "  name: indented-top",
            "examples:\n  - unquoted_item",
        ]
        for body in bad_bodies:
            with self.subTest(body=body):
                raw = "---\n" + (body if body else "name: x\ninvalid line") + "\n---\nbody\n"
                with self.assertRaises(FrontmatterError) as ctx:
                    parse_frontmatter(raw)
                err = ctx.exception
                self.assertGreaterEqual(err.line, 1)
                self.assertGreaterEqual(err.column, 1)
                self.assertIn("line ", str(err))

    def test_document_level_delimiters_tab_cr_bom(self) -> None:
        good = '---\nname: "x"\n---\nbody\n'
        for bad in (
            good.replace("\n", "\r\n"),
            '---\nname:\t"x"\n---\nbody\n',
            "\ufeff" + good,
            '---\n\nname: "x"\n---\nbody\n',
            '---\nname: "x"\n',
            'name: "x"\n---\nbody\n',
        ):
            with self.subTest(bad=repr(bad[:24])):
                with self.assertRaises(FrontmatterError):
                    parse_frontmatter(bad)
        doc = parse_frontmatter(good)
        self.assertEqual(doc.end_line, 3)
        self.assertEqual(doc.body, "body\n")


class SkillValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_obj = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp_obj.name)
        self.addCleanup(self._tmp_obj.cleanup)

    def _copy_skill(self) -> Path:
        dst = self.tmp / "hetun-shopcard-forge"
        shutil.copytree(SOURCE_SKILL, dst)
        return dst

    def test_source_skill_valid_and_root_has_no_skill_md(self) -> None:
        report = validate_skill(SOURCE_SKILL)
        self.assertTrue(report.valid, [(e.code, e.path, e.message) for e in report.errors])
        self.assertEqual(report.package_kind, "skill")
        self.assertEqual(report.target, "hetun-shopcard-forge")
        self.assertGreater(report.checked_files, 0)
        self.assertFalse((REPO_ROOT / "SKILL.md").exists())
        self.assertEqual(report.warnings, ())
        for item in report.errors + report.warnings:
            self.assertFalse(Path(item.path).is_absolute())
            self.assertNotIn(str(REPO_ROOT), item.path)

    def test_run_forge_help_from_two_different_cwd(self) -> None:
        script = SOURCE_SKILL / "scripts" / "run_forge.py"
        unrelated = self.tmp / "unrelated-cwd"
        unrelated.mkdir()
        for cwd in (REPO_ROOT, unrelated):
            with self.subTest(cwd_kind="repo" if cwd == REPO_ROOT else "unrelated"):
                proc = subprocess.run(
                    [sys.executable, str(script), "--help"],
                    cwd=str(cwd),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=60,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                for sub in ("demo", "render", "check", "preview"):
                    self.assertIn(sub, proc.stdout)

    def test_missing_version_and_bad_semver(self) -> None:
        skill_dir = self._copy_skill()
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        no_version = "\n".join(line for line in text.split("\n") if not line.startswith("version:"))
        _write_skill_text(skill_dir, no_version)
        report = validate_skill(skill_dir)
        self.assertFalse(report.valid)
        self.assertIn("SKILL_VERSION_INVALID", _codes(report))

        skill_dir2 = self.tmp / "second" / "hetun-shopcard-forge"
        shutil.copytree(SOURCE_SKILL, skill_dir2)
        bad_semver = text.replace('version: "0.1.0"', 'version: "1.2"')
        _write_skill_text(skill_dir2, bad_semver)
        report2 = validate_skill(skill_dir2)
        self.assertFalse(report2.valid)
        self.assertIn("SKILL_VERSION_INVALID", _codes(report2))

    def test_examples_four_missing_and_duplicate(self) -> None:
        skill_dir = self._copy_skill()
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        lines = text.split("\n")
        idx = next(i for i, line in enumerate(lines) if line.startswith("examples:"))
        four_lines = lines[:idx] + [
            "examples:",
            '  - "one"',
            '  - "two"',
            '  - "three"',
            '  - "four"',
        ] + lines[idx + 4 :]
        _write_skill_text(skill_dir, "\n".join(four_lines))
        report = validate_skill(skill_dir)
        self.assertFalse(report.valid)
        self.assertIn("SKILL_EXAMPLES_INVALID", _codes(report))

        # Missing examples block entirely.
        lines2 = text.split("\n")
        idx2 = next(i for i, line in enumerate(lines2) if line.startswith("examples:"))
        missing = "\n".join(lines2[:idx2] + lines2[idx2 + 4 :])
        _write_skill_text(skill_dir, missing)
        report_missing = validate_skill(skill_dir)
        self.assertFalse(report_missing.valid)
        self.assertIn("SKILL_EXAMPLES_MISSING", _codes(report_missing))

        dup_block = lines[:idx] + [
            "examples:",
            '  - "same"',
            '  - "same"',
        ] + lines[idx + 4 :]
        _write_skill_text(skill_dir, "\n".join(dup_block))
        report_dup = validate_skill(skill_dir)
        self.assertFalse(report_dup.valid)
        self.assertIn("SKILL_EXAMPLES_INVALID", _codes(report_dup))

    def test_colon_space_quoting_tab_crlf_and_angle_brackets(self) -> None:
        text = (SOURCE_SKILL / "SKILL.md").read_text(encoding="utf-8")
        first_desc = next(line for line in text.split("\n") if line.startswith('description: "'))

        mutations = [
            ("no_space_name", text.replace('name: "hetun-shopcard-forge"', "name:hetun-x", 1), "SKILL_FRONTMATTER_INVALID"),
            ("unquoted_colon_desc", text.replace(first_desc, "description: a: b", 1), "SKILL_FRONTMATTER_INVALID"),
            ("tab_in_line", text.replace(first_desc, first_desc + "\t", 1), None),
            ("angle_bracket_desc", text.replace(first_desc, 'description: "Bad <b> tag"', 1), "SKILL_DESCRIPTION_INVALID"),
        ]
        for label, mutated, expected_code in mutations:
            with self.subTest(case=label):
                skill_dir = self.tmp / label / "hetun-shopcard-forge"
                shutil.copytree(SOURCE_SKILL, skill_dir)
                _write_skill_text(skill_dir, mutated)
                report = validate_skill(skill_dir)
                self.assertFalse(report.valid, label)
                if expected_code:
                    self.assertIn(expected_code, _codes(report))

        with self.subTest(case="crlf_bytes"):
            skill_dir = self.tmp / "crlf" / "hetun-shopcard-forge"
            shutil.copytree(SOURCE_SKILL, skill_dir)
            crlf_bytes = (skill_dir / "SKILL.md").read_bytes().replace(b"\n", b"\r\n")
            (skill_dir / "SKILL.md").write_bytes(crlf_bytes)
            report = validate_skill(skill_dir)
            self.assertFalse(report.valid)
            self.assertIn("TEXT_CR_FORBIDDEN", _codes(report))

    def test_missing_script_forbidden_entries_and_hygiene_rules(self) -> None:
        skill_dir = self._copy_skill()
        (skill_dir / "scripts" / "run_forge.py").unlink()
        r1 = validate_skill(skill_dir)
        self.assertFalse(r1.valid)
        self.assertIn("SKILL_SCRIPT_MISSING", _codes(r1))

        skill_dir2 = self.tmp / "forbidden" / "hetun-shopcard-forge"
        shutil.copytree(SOURCE_SKILL, skill_dir2)
        (skill_dir2 / "hooks").mkdir()
        (skill_dir2 / "hooks" / "pre.md").write_text("hook\n", encoding="utf-8")
        r2 = validate_skill(skill_dir2)
        self.assertFalse(r2.valid)
        self.assertIn("FORBIDDEN_ENTRY", _codes(r2))

        skill_dir3 = self.tmp / "email" / "hetun-shopcard-forge"
        shutil.copytree(SOURCE_SKILL, skill_dir3)
        dirty_email = "contact " + "someone" + chr(64) + "mail" + "." + "example"
        with (skill_dir3 / "SKILL.md").open("a", encoding="utf-8") as handle:
            handle.write("\n" + dirty_email + "\n")
        r3 = validate_skill(skill_dir3)
        self.assertFalse(r3.valid)
        self.assertIn("TEXT_EMAIL_FORBIDDEN", _codes(r3))

        skill_dir4 = self.tmp / "abspath" / "hetun-shopcard-forge"
        shutil.copytree(SOURCE_SKILL, skill_dir4)
        mac_path = "/" + "Users" + "/" + "alice" + "/secret.txt"
        with (skill_dir4 / "SKILL.md").open("a", encoding="utf-8") as handle:
            handle.write("\nPath: " + mac_path + "\n")
        r4 = validate_skill(skill_dir4)
        self.assertFalse(r4.valid)
        self.assertIn("TEXT_ABSOLUTE_PATH_FORBIDDEN", _codes(r4))

    def test_bad_directory_name_and_missing_skill_md(self) -> None:
        dst = self.tmp / "not-hetun-prefix"
        shutil.copytree(SOURCE_SKILL, dst)
        r = validate_skill(dst)
        self.assertFalse(r.valid)
        self.assertIn("SKILL_NAME_INVALID", _codes(r))

        missing = self.tmp / "empty-skill"
        missing.mkdir()
        r2 = validate_skill(missing)
        self.assertFalse(r2.valid)
        self.assertIn("SKILL_MD_MISSING", _codes(r2))

    def test_embedded_src_without_cli_rejected_but_source_without_src_ok(self) -> None:
        self.assertTrue(validate_skill(SOURCE_SKILL).valid)
        skill_dir = self._copy_skill()
        (skill_dir / "src").mkdir()
        r = validate_skill(skill_dir)
        self.assertFalse(r.valid)
        self.assertIn("SKILL_RUNTIME_MISSING", _codes(r))

    def test_validator_rejects_non_path_api_arguments_with_forge_error(self) -> None:
        from src.contracts.errors import ForgeError

        with self.assertRaises(ForgeError) as ctx:
            validate_skill("skills/hetun-shopcard-forge")  # type: ignore[arg-type]
        self.assertEqual(ctx.exception.exit_code, 2)

        report = validate_skill(self.tmp / "does-not-exist")
        self.assertFalse(report.valid)
        self.assertIn("SKILL_DIR_NOT_FOUND", _codes(report))


if __name__ == "__main__":
    unittest.main()

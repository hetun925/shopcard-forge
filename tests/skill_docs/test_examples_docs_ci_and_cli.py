from __future__ import annotations

import dataclasses
import importlib.util
import inspect
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from src.contracts import ProductSpec, RulePack, read_json
from src.contracts.schemas import validate_payload
from tests.skill_docs._fixtures import REPO_ROOT, copy_template, template_zips_dir
from tools.package_validator import api
from tools.package_validator.api import (
    BuildResult,
    BuiltPackage,
    ValidationFinding,
    ValidationReport,
    main,
    validate_expert,
    validate_skill,
    validate_zip,
)

SKILL_SRC = REPO_ROOT / "skills" / "hetun-shopcard-forge"
SKILL_NAME = "hetun-shopcard-forge"


class ExamplesReadmeCiContractTests(unittest.TestCase):
    def test_example_json_files_pass_schemas_and_constraints(self) -> None:
        zh_path = REPO_ROOT / "examples" / "product.zh-CN.json"
        en_path = REPO_ROOT / "examples" / "product.en.json"
        custom_path = REPO_ROOT / "examples" / "custom_rule_pack.example.json"
        for p in (zh_path, en_path, custom_path):
            self.assertTrue(p.is_file(), str(p))

        zh = ProductSpec.from_dict(read_json(zh_path), validate=True)
        validate_payload(zh.to_dict(), "product_spec.schema.json")
        self.assertEqual(len(zh.colors), 21)
        self.assertEqual(len(zh.skus), 3)
        self.assertTrue(zh.spec_columns)
        self.assertIn("顶级", zh.title)

        en = ProductSpec.from_dict(read_json(en_path), validate=True)
        validate_payload(en.to_dict(), "product_spec.schema.json")
        self.assertEqual(len(en.colors), 21)
        self.assertEqual(len(en.skus), 3)
        self.assertTrue(en.spec_columns)
        self.assertIn("best", en.title.lower())

        custom = RulePack.from_dict(read_json(custom_path), validate=True)
        validate_payload(custom.to_dict(), "rule_pack.schema.json")
        self.assertEqual(custom.platform_id, "my_shop_custom")
        self.assertEqual(custom.pack_id, "my-shop-custom-example")
        self.assertNotIn("_", custom.pack_id)
        self.assertTrue(custom.source_note.strip())

    def test_examples_readme_has_hotplug_and_real_flags(self) -> None:
        text = (REPO_ROOT / "examples" / "README.md").read_text(encoding="utf-8")
        self.assertIn("my_shop_custom.json", text)
        self.assertIn("--platform my_shop_custom", text)
        self.assertIn("--rules-dir", text)
        self.assertIn("python -m src.cli render", text)
        self.assertIn("python -m src.cli check", text)
        self.assertIn("python -m src.cli preview", text)
        self.assertIn("python -m src.cli demo", text)
        self.assertIn("虚构", text)

    def test_readmes_cross_links_repo_and_category_table(self) -> None:
        en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        zh = (REPO_ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
        for text in (en, zh):
            self.assertIn("README.zh-CN.md" if text is en else "README.md", text)
            self.assertIn("https://github.com/hetun925/shopcard-forge", text)
            self.assertIn("hetun925", text)
            self.assertIn("MIT", text)
            self.assertIn("Python >= 3.10", text)
            self.assertIn("Pillow", text)
            self.assertIn("FONT_FALLBACK_ASCII", text)
            self.assertIn("CONTRACTS_TODO.md", text)
            self.assertIn("NOT_IMPLEMENTED", text)
            self.assertIn("70", text)
            # Release category table keywords and required values.
            self.assertIn("市场展示分类", text)
            self.assertIn("服务类目", text)
            for needle in (
                "效率工具 / 电商运营",
                "设计创意 → 电商视觉",
                "电商服务 → 商品主图与视觉制作",
                "销售与电商 / 电商运营工具",
                "商务服务 → 电商视觉设计",
                "销售与电商 / 电商增长与合规",
                "商务服务 → 电商全案视觉与合规",
                "07-SalesCommerce",
            ):
                self.assertIn(needle, text)
            self.assertNotIn("\r", text)
            self.assertTrue(text.endswith("\n"))
            for line in text.split("\n"):
                self.assertFalse(line.endswith(" ") or line.endswith("\t"))

    def test_ci_workflow_matrix_permissions_steps_and_yaml_if_available(self) -> None:
        ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
        text = ci_path.read_text(encoding="utf-8")
        self.assertIn("name: CI", text)
        for token in (
            "push:",
            "pull_request:",
            "workflow_dispatch:",
            "contents: read",
            "ubuntu-latest",
            "windows-latest",
            "macos-latest",
            '"3.10"',
            '"3.12"',
            '"3.13"',
            "fail-fast: false",
            "actions/checkout@v4",
            "persist-credentials: false",
            "actions/setup-python@v5",
            'python -m pip install --disable-pip-version-check "Pillow>=9.1"',
            "python tools/check_repo_hygiene.py",
            "python -m unittest discover -s tests -t . -v",
            "python -m src.cli demo --out-dir",
            "python -m tools.package_validator build --repo-root . --out-dir",
            "runner.temp",
            "shell: bash",
        ):
            self.assertIn(token, text)

        if importlib.util.find_spec("yaml") is not None:
            import yaml  # type: ignore

            doc = yaml.safe_load(text)
            self.assertIsInstance(doc, dict)
            self.assertEqual(doc.get("name"), "CI")
            self.assertEqual(doc.get("permissions"), {"contents": "read"})
            triggers = doc.get("on", doc.get(True))
            self.assertIsNotNone(triggers)
            self.assertIn("push", triggers)
            self.assertIn("pull_request", triggers)
            self.assertIn("workflow_dispatch", triggers)
            strategy = doc["jobs"]["verify"]["strategy"]
            self.assertFalse(strategy["fail-fast"])
            matrix = strategy["matrix"]
            self.assertEqual(matrix["os"], ["ubuntu-latest", "windows-latest", "macos-latest"])
            self.assertEqual(matrix["python-version"], ["3.10", "3.12"])
            self.assertIn({"os": "ubuntu-latest", "python-version": "3.13"}, matrix["include"])
            for step in doc["jobs"]["verify"]["steps"]:
                if "run" in step:
                    self.assertEqual(step.get("shell"), "bash")


class PublicApiAndCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_obj = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp_obj.name)
        self.addCleanup(self._tmp_obj.cleanup)

    def test_locked_signatures_and_dataclass_fields(self) -> None:
        sig = inspect.signature(api.validate_skill)
        params = list(sig.parameters.values())
        self.assertEqual([p.name for p in params], ["skill_dir", "zip_path"])
        self.assertEqual(params[1].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIsNone(params[1].default)

        sig = inspect.signature(api.validate_expert)
        params = list(sig.parameters.values())
        self.assertEqual([p.name for p in params], ["expert_dir", "zip_path"])
        self.assertEqual(params[1].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIsNone(params[1].default)

        sig = inspect.signature(api.validate_zip)
        params = list(sig.parameters.values())
        self.assertEqual([p.name for p in params], ["zip_path", "source_dir"])
        self.assertEqual(params[0].kind, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        self.assertEqual(params[1].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(params[1].default, inspect.Parameter.empty)

        sig = inspect.signature(api.build_packages)
        params = list(sig.parameters.values())
        self.assertEqual([p.name for p in params], ["repo_root", "output_dir", "codebuddy_compat"])
        self.assertEqual(params[2].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(params[2].default, False)

        sig = inspect.signature(api.main)
        params = list(sig.parameters.values())
        self.assertEqual([p.name for p in params], ["argv"])
        self.assertIsNone(params[0].default)

        self.assertEqual(
            [f.name for f in dataclasses.fields(ValidationFinding)],
            ["code", "message", "path", "severity"],
        )
        self.assertEqual(
            [f.name for f in dataclasses.fields(ValidationReport)],
            ["package_kind", "target", "valid", "errors", "warnings", "checked_files"],
        )
        self.assertEqual(
            [f.name for f in dataclasses.fields(BuiltPackage)],
            ["kind", "name", "zip_rel_path", "sha256", "size_bytes", "valid"],
        )
        self.assertEqual(
            [f.name for f in dataclasses.fields(BuildResult)],
            ["output_dir_name", "packages", "reports", "ok"],
        )

    def test_warning_only_report_remains_valid(self) -> None:
        rep = ValidationReport.from_findings(
            "skill",
            "hetun-shopcard-forge",
            [ValidationFinding("SOME_WARNING", "non-blocking hint", path="SKILL.md", severity="warning")],
            checked_files=3,
        )
        self.assertTrue(rep.valid)
        self.assertEqual(rep.errors, ())
        self.assertEqual(len(rep.warnings), 1)

    def test_main_in_process_success_and_exit_6_with_json_findings(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code_ok = main(["skill", "--path", str(SKILL_SRC)])
        self.assertEqual(code_ok, 0)
        data_ok = json.loads(buf.getvalue())
        self.assertTrue(data_ok["valid"])

        # Build an invalid skill directory (bad semver).
        bad_parent = self.tmp / "bad-skill-parent"
        bad_parent.mkdir()
        bad_skill = copy_skill_to(bad_parent)
        text = (bad_skill / "SKILL.md").read_text(encoding="utf-8").replace('version: "0.1.0"', 'version: "bad"')
        (bad_skill / "SKILL.md").write_bytes(text.encode("utf-8"))
        buf_bad = io.StringIO()
        with redirect_stdout(buf_bad):
            code_bad = main(["skill", "--path", str(bad_skill)])
        self.assertEqual(code_bad, 6)
        payload = json.loads(buf_bad.getvalue())
        self.assertFalse(payload["valid"])
        self.assertTrue(payload["errors"])
        self.assertIn("code", payload["errors"][0])
        self.assertNotIn(str(bad_skill), buf_bad.getvalue())

        # Unassembled expert directory -> exit 6 via main.
        buf_exp = io.StringIO()
        with redirect_stdout(buf_exp):
            code_exp = main(["expert", "--path", str(REPO_ROOT / "experts" / "hetun-shopcard-team")])
        self.assertEqual(code_exp, 6)
        self.assertFalse(json.loads(buf_exp.getvalue())["valid"])

        # zip subcommand positive.
        zdir = template_zips_dir()
        src_parent = self.tmp / "zip-src"
        src_parent.mkdir()
        with zipfile.ZipFile(zdir / f"{SKILL_NAME}.zip") as zf:
            zf.extractall(src_parent)
        buf_zip = io.StringIO()
        with redirect_stdout(buf_zip):
            code_zip = main(["zip", "--zip", str(zdir / f"{SKILL_NAME}.zip"), "--source", str(src_parent / SKILL_NAME)])
        self.assertEqual(code_zip, 0, buf_zip.getvalue())

        # expert subcommand positive on staged copy with zip_path option omitted and supplied.
        exp_dir = copy_template("hetun-shopcard-maker", self.tmp / "expert-check")
        buf_e = io.StringIO()
        with redirect_stdout(buf_e):
            self.assertEqual(main(["expert", "--path", str(exp_dir)]), 0)
        self.assertTrue(json.loads(buf_e.getvalue())["valid"])
        self.assertTrue(validate_expert(exp_dir).valid)

    def test_main_build_returns_0_and_subprocess_module_runner(self) -> None:
        out_dir = self.tmp / "cli-packages"
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["build", "--repo-root", str(REPO_ROOT), "--out-dir", str(out_dir)])
        self.assertEqual(code, 0, buf.getvalue()[:500])
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["packages"]), 3)

        # Subprocess invocation of python -m tools.package_validator from repo root.
        proc_ok = subprocess.run(
            [sys.executable, "-m", "tools.package_validator", "skill", "--path", str(SKILL_SRC)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        self.assertEqual(proc_ok.returncode, 0, proc_ok.stderr)
        self.assertTrue(json.loads(proc_ok.stdout)["valid"])

        bad_dir = self.tmp / "not-a-skill-dir"
        bad_dir.mkdir()
        proc_bad = subprocess.run(
            [sys.executable, "-m", "tools.package_validator", "skill", "--path", str(bad_dir)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        self.assertEqual(proc_bad.returncode, 6)
        self.assertFalse(json.loads(proc_bad.stdout)["valid"])
        self.assertEqual(proc_bad.stderr, "")

        # ForgeError path (missing build input repo root) -> non-6 mapped exit and JSON on stderr.
        err_buf = io.StringIO()
        with redirect_stderr(err_buf), redirect_stdout(io.StringIO()):
            code_err = main(["build", "--repo-root", str(self.tmp / "no-repo"), "--out-dir", str(self.tmp / "unused")])
        self.assertEqual(code_err, 3)
        err_payload = json.loads(err_buf.getvalue())
        self.assertFalse(err_payload["ok"])

    def test_validate_zip_with_validate_skill_and_expert_merges_findings(self) -> None:
        zdir = template_zips_dir()
        parent = self.tmp / "merged"
        parent.mkdir()
        with zipfile.ZipFile(zdir / f"{SKILL_NAME}.zip") as zf:
            zf.extractall(parent)
        skill_dir = parent / SKILL_NAME
        r_skill = validate_skill(skill_dir, zip_path=zdir / f"{SKILL_NAME}.zip")
        self.assertTrue(r_skill.valid, [(f.code, f.message) for f in r_skill.errors])

        exp_parent = self.tmp / "merged-expert"
        exp_parent.mkdir()
        with zipfile.ZipFile(zdir / "hetun-shopcard-team.zip") as zf:
            zf.extractall(exp_parent)
        exp_dir = exp_parent / "hetun-shopcard-team"
        r_exp = validate_expert(exp_dir, zip_path=zdir / "hetun-shopcard-team.zip")
        self.assertTrue(r_exp.valid, [(f.code, f.message) for f in r_exp.errors])


def copy_skill_to(parent: Path) -> Path:
    dst = parent / SKILL_NAME
    shutil.copytree(SKILL_SRC, dst)
    return dst


if __name__ == "__main__":
    unittest.main()

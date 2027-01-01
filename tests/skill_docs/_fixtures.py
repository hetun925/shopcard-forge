"""Shared assembled-package fixtures for branch tests (built via real build_packages)."""

from __future__ import annotations

import atexit
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from tools.package_validator.api import build_packages

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_NAMES = ("hetun-shopcard-forge", "hetun-shopcard-maker", "hetun-shopcard-team")

_CACHE: dict[str, object] = {}


def templates_root() -> Path:
    """Return a cached directory holding extracted assembled packages named by package ID."""

    if "root" not in _CACHE:
        tmp = tempfile.TemporaryDirectory(prefix="scf-test-templates-")
        _CACHE["tmp_obj"] = tmp
        atexit.register(tmp.cleanup)
        base = Path(tmp.name)
        zip_out = base / "zips"
        result = build_packages(REPO_ROOT, zip_out)
        if not result.ok:
            codes = [(r.target, [(f.code, f.path, f.message) for f in r.errors]) for r in result.reports if not r.valid]
            raise AssertionError(f"baseline build_packages failed: {codes}")
        extract_root = base / "assembled"
        extract_root.mkdir()
        for name in PACKAGE_NAMES:
            with zipfile.ZipFile(zip_out / f"{name}.zip", "r") as zf:
                zf.extractall(extract_root)
        _CACHE["root"] = extract_root
        _CACHE["zips"] = zip_out
    return Path(_CACHE["root"])  # type: ignore[arg-type]


def template_zips_dir() -> Path:
    templates_root()
    return Path(_CACHE["zips"])  # type: ignore[arg-type]


def copy_template(name: str, parent_dir: Path, dir_name: str | None = None) -> Path:
    dst = parent_dir / (dir_name or name)
    shutil.copytree(templates_root() / name, dst)
    return dst


def read_plugin(pkg_dir: Path) -> dict:
    return json.loads((pkg_dir / ".workbuddy-plugin" / "plugin.json").read_text(encoding="utf-8"))


def write_plugin(pkg_dir: Path, data: dict) -> None:
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    (pkg_dir / ".workbuddy-plugin" / "plugin.json").write_bytes(text.encode("utf-8"))


def read_settings(pkg_dir: Path) -> dict:
    return json.loads((pkg_dir / "settings.json").read_text(encoding="utf-8"))


def write_settings(pkg_dir: Path, data: dict) -> None:
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    (pkg_dir / "settings.json").write_bytes(text.encode("utf-8"))


def codes_of(report) -> set[str]:
    return {item.code for item in report.errors}

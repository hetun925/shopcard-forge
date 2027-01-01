"""Private implementation engine for package_validator.

Only standard library modules are used here; Pillow is imported lazily inside
avatar validation. Every ordinary validation failure is reported as findings,
never raised as an exception, and reported paths are package-relative POSIX paths.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
import zlib
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Sequence

from src.contracts.errors import EXIT_PACKAGE_VALIDATION, ErrorCode, ForgeError
from src.contracts.io import atomic_write_bytes, canonical_json_text
from src.contracts.paths import normalize_rel_posix
from tools.package_validator.frontmatter import FrontmatterError, parse_frontmatter

KEBAB_HETUN_RE = re.compile(r"^hetun-[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
AGENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+" + chr(64) + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
DRIVE_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:" + r"[\\/]")
MAC_HOME_RE = re.compile(re.escape("/" + "Users" + "/") + r"[^\s\"'<>]+")
LINUX_HOME_RE = re.compile(re.escape("/" + "home" + "/") + r"[A-Za-z0-9._-]+/")
TOOLS_LINE_RE = re.compile(r"^ +tools *:")

OFFICIAL_CATEGORY_IDS = frozenset(
    {
        "01-ProductDesign",
        "02-Engineering",
        "03-GameSpatial",
        "04-DataAI",
        "05-MarketingGrowth",
        "06-ContentCreative",
        "07-SalesCommerce",
        "08-FinanceInvestment",
        "09-OperationsHR",
        "10-ProjectQuality",
        "11-SecurityCompliance",
        "12-IndustryConsultant",
    }
)
OFFICIAL_HOMEPAGE = "https://github.com/hetun925/shopcard-forge"
SKILL_NAME = "hetun-shopcard-forge"
SOLO_NAME = "hetun-shopcard-maker"
TEAM_NAME = "hetun-shopcard-team"
TEAM_LEAD_ID = "hetun-shopcard-team-lead"

ZIP_TEXT_SUFFIXES = (".py", ".json", ".md", ".yml", ".yaml", ".txt", ".html", ".css", ".js", ".toml")
HYGIENE_TEXT_SUFFIXES = ZIP_TEXT_SUFFIXES + (".svg",)
MAX_AVATAR_BYTES = 500 * 1024

COPY_EXCLUDE_DIRS = {".git", "__pycache__", ".pytest_cache", ".workbuddy-build", ".mypy_cache", ".ruff_cache"}
COPY_EXCLUDE_NAMES = {".DS_Store", "Thumbs.db", ".gitkeep"}
FORBIDDEN_ROOT_DIRS = {"hooks", "commands"}
FORBIDDEN_ANY_DIR = {".git", "__pycache__", ".pytest_cache", ".workbuddy-build"}
FORBIDDEN_FILE_NAMES = {".lsp.json", ".gitkeep", ".DS_Store", "Thumbs.db"}
PLUGIN_RESERVED_SUBDIRS = {"agents", "skills", "avatars", "bin"}


def _require_path(value: Any, name: str) -> Path:
    if not isinstance(value, Path):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"{name} must be a pathlib.Path")
    return value


def _safe_target(name: str, fallback: str) -> str:
    if not isinstance(name, str) or not name.strip():
        return fallback
    cleaned = "".join(ch for ch in name if ch not in "\r\n\\/:{}")[:180].strip()
    return cleaned or fallback


def _is_safe_rel(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        normalize_rel_posix(value)
    except ForgeError:
        return False
    return True


def _safe_finding_path(value: Any) -> str:
    if _is_safe_rel(value) and len(value) <= 290:
        return value
    return ""


def _is_bilingual(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and set(value.keys()) == {"en", "zh"}
        and isinstance(value.get("en"), str)
        and bool(value["en"].strip())
        and isinstance(value.get("zh"), str)
        and bool(value["zh"].strip())
    )


def _contains_email(value: Any) -> bool:
    if isinstance(value, str):
        return EMAIL_RE.search(value) is not None
    if isinstance(value, dict):
        return any(_contains_email(k) or _contains_email(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(_contains_email(item) for item in value)
    return False


class _Collector:
    def __init__(self) -> None:
        self.findings = []
        self.checked: set[str] = set()
        self.extra_checked = 0

    def add(self, code: str, message: str, path: str = "", severity: str = "error") -> None:
        from tools.package_validator.api import ValidationFinding

        clean_message = " ".join(str(message).replace("\r", " ").split())[:480] or str(code)
        self.findings.append(
            ValidationFinding(
                code=str(code)[:64],
                message=clean_message,
                path=_safe_finding_path(path),
                severity=severity,
            )
        )

    def extend_report(self, report) -> None:
        self.findings.extend(report.errors)
        self.findings.extend(report.warnings)


def _is_excluded_for_package(path: Path, root: Path) -> bool:
    try:
        rel_parts = path.relative_to(root).parts
    except ValueError:
        return True
    for part in rel_parts[:-1]:
        if part in COPY_EXCLUDE_DIRS:
            return True
    name = rel_parts[-1]
    if name in COPY_EXCLUDE_NAMES:
        return True
    if name.endswith(".pyc") or name.endswith(".tmp"):
        return True
    return False


def package_files(root: Path) -> dict[str, Path]:
    """Return sorted mapping of package-relative POSIX path -> file Path."""

    if not root.is_dir():
        return {}
    entries: list[tuple[str, Path]] = []
    for candidate in root.rglob("*"):
        if not candidate.is_file() or candidate.is_symlink():
            continue
        if _is_excluded_for_package(candidate, root):
            continue
        rel = candidate.relative_to(root).as_posix()
        if _is_safe_rel(rel):
            entries.append((rel, candidate))
    entries.sort(key=lambda item: item[0])
    return dict(entries)


def _audit_package_tree(root: Path, collector: _Collector) -> None:
    if not root.is_dir():
        return
    for current, dirnames, filenames in os.walk(root, topdown=True):
        dirnames.sort()
        filenames.sort()
        current_path = Path(current)
        rel_dir = current_path.relative_to(root)
        kept_dirs: list[str] = []
        for dname in dirnames:
            drel = (rel_dir / dname).as_posix()
            parts = PurePosixPath(drel).parts
            if any(part in FORBIDDEN_ANY_DIR for part in parts):
                collector.add("FORBIDDEN_ENTRY", f"Forbidden directory in package: {dname}", path=drel)
                continue
            if parts and parts[0] in FORBIDDEN_ROOT_DIRS:
                collector.add("FORBIDDEN_ENTRY", f"Forbidden top-level directory: {parts[0]}/", path=drel)
                continue
            if ".workbuddy-plugin" in parts:
                idx = parts.index(".workbuddy-plugin")
                if len(parts) >= idx + 2 and parts[idx + 1] in PLUGIN_RESERVED_SUBDIRS:
                    collector.add(
                        "PLUGIN_SUBDIR_FORBIDDEN",
                        "agents/skills/avatars/bin directories must live at package root, not inside .workbuddy-plugin",
                        path=drel,
                    )
                    continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in filenames:
            frel = (rel_dir / fname).as_posix()
            parts = PurePosixPath(frel).parts
            fpath = current_path / fname
            if not fpath.is_file() or fpath.is_symlink():
                collector.add("FORBIDDEN_ENTRY", "Symlink or non-regular file is not allowed in packages", path=frel)
                continue
            if (
                any(part in FORBIDDEN_ANY_DIR for part in parts)
                or (parts and parts[0] in FORBIDDEN_ROOT_DIRS)
                or fname in FORBIDDEN_FILE_NAMES
                or fname.endswith(".pyc")
            ):
                collector.add("FORBIDDEN_ENTRY", f"Forbidden file in package: {fname}", path=frel)
                continue
            if ".workbuddy-plugin" in parts:
                idx = parts.index(".workbuddy-plugin")
                if len(parts) >= idx + 2 and parts[idx + 1] in PLUGIN_RESERVED_SUBDIRS:
                    collector.add("PLUGIN_SUBDIR_FORBIDDEN", "Forbidden nested directory under .workbuddy-plugin", path=frel)
                    continue
            collector.checked.add(frel)
            if PurePosixPath(fname).suffix.lower() not in HYGIENE_TEXT_SUFFIXES and fname != "LICENSE":
                continue
            try:
                raw = fpath.read_bytes()
            except OSError:
                collector.add("PACKAGE_READ_FAILED", "Unable to read package file", path=frel)
                continue
            if raw.startswith(b"\xef\xbb\xbf"):
                collector.add("TEXT_UTF8_BOM", "Text file must not start with a UTF-8 BOM", path=frel)
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                collector.add("TEXT_UTF8_INVALID", "Text file is not valid UTF-8", path=frel)
                continue
            if b"\r" in raw:
                collector.add("TEXT_CR_FORBIDDEN", "Text file contains CR line endings (LF required)", path=frel)
            if EMAIL_RE.search(text) is not None:
                collector.add("TEXT_EMAIL_FORBIDDEN", "Text file contains an email address literal", path=frel)
            if DRIVE_RE.search(text) or MAC_HOME_RE.search(text) or LINUX_HOME_RE.search(text):
                collector.add("TEXT_ABSOLUTE_PATH_FORBIDDEN", "Text file contains an absolute drive or personal home path", path=frel)


def _audit_avatar(pkg_dir: Path, rel: Any, collector: _Collector, expected_rel: str | None = None) -> None:
    if not _is_safe_rel(rel) or not rel.startswith("avatars/") or not rel.endswith(".png"):
        collector.add("AVATAR_PATH_INVALID", "Avatar path must be a safe relative PNG path under avatars/", path="")
        return
    if expected_rel is not None and rel != expected_rel:
        collector.add("AVATAR_PATH_INVALID", f"Top-level avatar path should be '{expected_rel}' (got '{rel}')", path=rel)
    target = pkg_dir.joinpath(*rel.split("/"))
    try:
        target.resolve().relative_to(pkg_dir.resolve())
    except ValueError:
        collector.add("AVATAR_PATH_INVALID", "Avatar path escapes package root", path=rel)
        return
    if not target.is_file():
        collector.add("AVATAR_NOT_FOUND", f"Avatar file not found: {rel}", path=rel)
        return
    try:
        size = target.stat().st_size
    except OSError:
        collector.add("AVATAR_NOT_FOUND", f"Avatar file cannot be stat-ed: {rel}", path=rel)
        return
    if size <= 0 or size > MAX_AVATAR_BYTES:
        collector.add(
            "AVATAR_TOO_LARGE" if size > MAX_AVATAR_BYTES else "AVATAR_EMPTY",
            f"Avatar file size is {size} bytes (allowed range 1..{MAX_AVATAR_BYTES})",
            path=rel,
        )

    from PIL import Image

    try:
        with Image.open(target) as img:
            fmt = img.format
            width, height = img.size
            img.load()
    except Exception:
        collector.add("AVATAR_DECODE_FAILED", f"Avatar cannot be decoded as an image: {rel}", path=rel)
        return
    if fmt != "PNG":
        collector.add("AVATAR_FORMAT_INVALID", f"Avatar must be real PNG data (got format {fmt})", path=rel)
    if (width, height) != (512, 512):
        collector.add("AVATAR_SIZE_INVALID", f"Avatar dimensions must be 512x512 (got {width}x{height})", path=rel)


def _merge_zip_findings(collector: _Collector, zip_path: Path, source_dir: Path) -> None:
    zreport = _validate_zip(zip_path, source_dir=source_dir)
    collector.extend_report(zreport)
    collector.extra_checked += zreport.checked_files


def _validate_skill(skill_dir: Path, zip_path: Path | None = None):
    from tools.package_validator.api import ValidationReport

    _require_path(skill_dir, "skill_dir")
    if zip_path is not None:
        _require_path(zip_path, "zip_path")
    target = _safe_target(skill_dir.name, "skill")
    collector = _Collector()

    if not skill_dir.is_dir():
        collector.add("SKILL_DIR_NOT_FOUND", "Skill directory does not exist")
        if zip_path is not None:
            _merge_zip_findings(collector, zip_path, skill_dir)
        return ValidationReport.from_findings(
            "skill", target, collector.findings, checked_files=len(collector.checked) + collector.extra_checked
        )

    _audit_package_tree(skill_dir, collector)
    if not KEBAB_HETUN_RE.fullmatch(skill_dir.name):
        collector.add("SKILL_NAME_INVALID", "Skill directory name must be hetun- prefixed kebab-case", path="")

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        collector.add("SKILL_MD_MISSING", "SKILL.md is missing at skill package root", path="SKILL.md")
    else:
        try:
            raw = skill_md.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            collector.add("SKILL_FRONTMATTER_INVALID", "SKILL.md is unreadable or not valid UTF-8", path="SKILL.md")
        else:
            try:
                doc = parse_frontmatter(text)
            except FrontmatterError as exc:
                collector.add("SKILL_FRONTMATTER_INVALID", str(exc), path="SKILL.md")
            else:
                fm = doc.data
                name = fm.get("name")
                if not isinstance(name, str) or name != skill_dir.name or not KEBAB_HETUN_RE.fullmatch(name):
                    collector.add("SKILL_NAME_INVALID", "SKILL.md name must equal its hetun- kebab-case directory name", path="SKILL.md")
                desc = fm.get("description")
                if not isinstance(desc, str) or not desc.strip() or "<" in desc or ">" in desc:
                    collector.add("SKILL_DESCRIPTION_INVALID", "description must be non-empty and contain no '<' or '>'", path="SKILL.md")
                version = fm.get("version")
                if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
                    collector.add("SKILL_VERSION_INVALID", "version is required and must be a semver string like 0.1.0", path="SKILL.md")
                if fm.get("license") != "MIT":
                    collector.add("SKILL_LICENSE_INVALID", "license must be 'MIT'", path="SKILL.md")
                if fm.get("author") != "hetun925":
                    collector.add("SKILL_AUTHOR_INVALID", "author must be the string 'hetun925'", path="SKILL.md")
                if "examples" not in fm:
                    collector.add("SKILL_EXAMPLES_MISSING", "examples key is required in SKILL.md frontmatter", path="SKILL.md")
                else:
                    examples = fm["examples"]
                    if (
                        not isinstance(examples, list)
                        or len(examples) > 3
                        or not all(isinstance(item, str) and item.strip() for item in examples)
                        or len(set(examples)) != len(examples)
                    ):
                        collector.add("SKILL_EXAMPLES_INVALID", "examples must be 0..3 unique non-empty strings", path="SKILL.md")

    if not (skill_dir / "scripts" / "run_forge.py").is_file():
        collector.add("SKILL_SCRIPT_MISSING", "scripts/run_forge.py is required", path="scripts/run_forge.py")
    src_dir = skill_dir / "src"
    if src_dir.exists() and not (src_dir / "cli.py").is_file():
        collector.add("SKILL_RUNTIME_MISSING", "Embedded src/ directory exists but src/cli.py is missing", path="src/cli.py")

    if zip_path is not None:
        if Path(zip_path).stem != skill_dir.name:
            collector.add("SKILL_ZIP_NAME_MISMATCH", "ZIP filename stem must equal skill package name", path="")
        _merge_zip_findings(collector, zip_path, skill_dir)

    return ValidationReport.from_findings(
        "skill", target, collector.findings, checked_files=len(collector.checked) + collector.extra_checked
    )


def _audit_agent_md_files(expert_dir: Path, collector: _Collector):
    agents_dir = expert_dir / "agents"
    parsed: dict[str, dict[str, Any]] = {}
    texts: dict[str, str] = {}
    md_stems: set[str] = set()
    if not agents_dir.is_dir():
        collector.add("AGENTS_DIR_MISSING", "agents/ directory is missing", path="agents")
        return parsed, texts, md_stems

    for candidate in sorted(agents_dir.rglob("*.md"), key=lambda p: p.as_posix()):
        if candidate.parent != agents_dir:
            rel_nested = candidate.relative_to(expert_dir).as_posix()
            collector.add("AGENT_FILES_MISMATCH", "Agent markdown files must sit directly under agents/", path=rel_nested)
            continue
        if not candidate.is_file():
            continue
        stem = candidate.stem
        md_stems.add(stem)
        rel = f"agents/{candidate.name}"
        collector.checked.add(rel)
        try:
            raw = candidate.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            collector.add("AGENT_MD_ENCODING", "Agent markdown must be readable UTF-8 text", path=rel)
            continue
        texts[stem] = text
        try:
            doc = parse_frontmatter(text)
        except FrontmatterError as exc:
            collector.add("AGENT_FRONTMATTER_INVALID", str(exc), path=rel)
            continue
        fm_lines = text.split("\n")[1 : doc.end_line - 1]
        raw_has_tools = any(TOOLS_LINE_RE.match(line) for line in fm_lines)
        if raw_has_tools or "tools" in doc.data:
            collector.add("AGENT_TOOLS_FORBIDDEN", "Agent frontmatter must not define a 'tools' key", path=rel)

        fm = doc.data
        if fm.get("name") != stem or not isinstance(fm.get("name"), str):
            collector.add("AGENT_NAME_MISMATCH", f"Frontmatter name must equal file stem '{stem}'", path=rel)
        desc = fm.get("description")
        if not isinstance(desc, str) or not desc.strip():
            collector.add("AGENT_DESCRIPTION_INVALID", "Agent description must be a non-empty string", path=rel)
        if not _is_bilingual(fm.get("displayName")):
            collector.add("AGENT_BILINGUAL_INVALID", "Agent displayName must be a non-empty {en, zh} map", path=rel)
        if not _is_bilingual(fm.get("profession")):
            collector.add("AGENT_BILINGUAL_INVALID", "Agent profession must be a non-empty {en, zh} map", path=rel)
        mt = fm.get("maxTurns")
        if isinstance(mt, bool) or not isinstance(mt, int):
            collector.add("AGENT_MAX_TURNS_INVALID", "Agent maxTurns must be an integer", path=rel)
        if "skills" in fm:
            sk = fm["skills"]
            if not isinstance(sk, list) or not all(isinstance(s, str) and s.strip() for s in sk):
                collector.add("AGENT_SKILLS_INVALID", "Agent skills must be a string list when present", path=rel)
        parsed[stem] = fm

    return parsed, texts, md_stems


def _load_json_dict(path: Path) -> tuple[Any | None, str]:
    try:
        raw = path.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            return None, "BOM is not allowed in JSON files"
        return json.loads(raw.decode("utf-8")), ""
    except OSError:
        return None, "JSON file could not be read"
    except (UnicodeDecodeError, ValueError):
        return None, "JSON file is not valid UTF-8 JSON"


def _validate_expert(expert_dir: Path, zip_path: Path | None = None):
    from tools.package_validator.api import ValidationReport

    _require_path(expert_dir, "expert_dir")
    if zip_path is not None:
        _require_path(zip_path, "zip_path")
    manifest_rel = ".workbuddy-plugin/plugin.json"
    target = _safe_target(expert_dir.name, "expert")
    collector = _Collector()

    if not expert_dir.is_dir():
        collector.add("EXPERT_DIR_NOT_FOUND", "Expert package directory does not exist")
        if zip_path is not None:
            _merge_zip_findings(collector, zip_path, expert_dir)
        return ValidationReport.from_findings(
            "expert", target, collector.findings, checked_files=len(collector.checked) + collector.extra_checked
        )

    _audit_package_tree(expert_dir, collector)

    # Embedded skill is mandatory in assembled packages (never satisfied in bare source trees).
    embedded_skill_root = expert_dir / "skills" / SKILL_NAME
    embedded_skill_md = embedded_skill_root / "SKILL.md"
    if not embedded_skill_md.is_file():
        collector.add(
            "EXPERT_SKILL_MISSING",
            f"Embedded skill {SKILL_NAME} with SKILL.md is missing (package must be assembled)",
            path=f"skills/{SKILL_NAME}/SKILL.md",
        )

    plugin_path = expert_dir / ".workbuddy-plugin" / "plugin.json"
    if not plugin_path.is_file():
        collector.add("PLUGIN_MANIFEST_MISSING", "Missing .workbuddy-plugin/plugin.json", path=manifest_rel)
        plugin: dict[str, Any] | None = None
    else:
        data, err = _load_json_dict(plugin_path)
        if err or not isinstance(data, dict):
            collector.add("PLUGIN_MANIFEST_INVALID", f"plugin.json must be a valid JSON object ({err or 'not an object'})", path=manifest_rel)
            plugin = None
        else:
            plugin = data
            collector.checked.add(manifest_rel)

    settings_path = expert_dir / "settings.json"
    settings_data: dict[str, Any] | None = None
    if settings_path.is_file():
        sdata, serr = _load_json_dict(settings_path)
        collector.checked.add("settings.json")
        if serr or not isinstance(sdata, dict):
            collector.add("SETTINGS_MISMATCH", f"settings.json must be a valid JSON object ({serr or 'not an object'})", path="settings.json")
        else:
            settings_data = sdata

    md_parsed, md_texts, md_stems = _audit_agent_md_files(expert_dir, collector)

    if plugin is not None:
        _validate_plugin_fields(
            expert_dir=expert_dir,
            plugin=plugin,
            settings_data=settings_data,
            settings_exists=settings_path.is_file(),
            md_parsed=md_parsed,
            md_texts=md_texts,
            md_stems=md_stems,
            zip_path=zip_path,
            manifest_rel=manifest_rel,
            collector=collector,
        )

    # Optional .codebuddy-plugin mirror must parse to an identical JSON document.
    cb_manifest = expert_dir / ".codebuddy-plugin" / "plugin.json"
    if cb_manifest.exists():
        collector.checked.add(".codebuddy-plugin/plugin.json")
        if not cb_manifest.is_file() or plugin is None:
            collector.add("CODEBUDDY_PLUGIN_MISMATCH", ".codebuddy-plugin/plugin.json must mirror .workbuddy-plugin/plugin.json", path=".codebuddy-plugin/plugin.json")
        else:
            cb_data, cb_err = _load_json_dict(cb_manifest)
            wb_data, wb_err = _load_json_dict(plugin_path)
            if cb_err or wb_err or cb_data != wb_data:
                collector.add(
                    "CODEBUDDY_PLUGIN_MISMATCH",
                    ".codebuddy-plugin/plugin.json content differs from .workbuddy-plugin/plugin.json",
                    path=".codebuddy-plugin/plugin.json",
                )

    if zip_path is not None:
        _merge_zip_findings(collector, zip_path, expert_dir)

    return ValidationReport.from_findings(
        "expert", target, collector.findings, checked_files=len(collector.checked) + collector.extra_checked
    )


def _validate_plugin_fields(
    *,
    expert_dir: Path,
    plugin: dict[str, Any],
    settings_data: dict[str, Any] | None,
    settings_exists: bool,
    md_parsed: dict[str, dict[str, Any]],
    md_texts: dict[str, str],
    md_stems: set[str],
    zip_path: Path | None,
    manifest_rel: str,
    collector: _Collector,
) -> None:
    # Naming and 4-way package identity.
    pname = plugin.get("name")
    pplugin = plugin.get("plugin")
    identity_values = [expert_dir.name, pname, pplugin]
    if zip_path is not None:
        identity_values.append(Path(zip_path).stem)
    if any(not isinstance(v, str) for v in identity_values) or len(set(identity_values)) != 1:
        collector.add("NAME_4WAY_MISMATCH", "Directory name, ZIP stem (if supplied), plugin.name, and plugin.plugin must all be identical", path=manifest_rel)
    if not isinstance(pname, str) or not KEBAB_HETUN_RE.fullmatch(pname):
        collector.add("PLUGIN_NAME_INVALID", "plugin.name must be hetun- prefixed kebab-case", path=manifest_rel)
    if not isinstance(pplugin, str) or not KEBAB_HETUN_RE.fullmatch(pplugin):
        collector.add("PLUGIN_NAME_INVALID", "plugin.plugin must be hetun- prefixed kebab-case", path=manifest_rel)

    version = plugin.get("version")
    if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
        collector.add("PLUGIN_VERSION_INVALID", "version must be a semver string", path=manifest_rel)
    desc = plugin.get("description")
    if (
        not isinstance(desc, str)
        or not desc.strip()
        or "\n" in desc
        or "\r" in desc
        or any(ord(ch) >= 128 for ch in desc)
    ):
        collector.add("PLUGIN_DESCRIPTION_INVALID", "description must be a non-empty English ASCII one-liner", path=manifest_rel)
    if plugin.get("author") != {"name": "hetun925"}:
        collector.add("PLUGIN_AUTHOR_INVALID", "author must be exactly {\"name\": \"hetun925\"} with no email", path=manifest_rel)
    if _contains_email(plugin):
        collector.add("PLUGIN_EMAIL_FORBIDDEN", "plugin.json must not contain email addresses", path=manifest_rel)
    if plugin.get("license") != "MIT":
        collector.add("PLUGIN_LICENSE_INVALID", "license must be MIT", path=manifest_rel)
    if plugin.get("homepage") != OFFICIAL_HOMEPAGE:
        collector.add("PLUGIN_HOMEPAGE_INVALID", "homepage must be the shopcard-forge repository URL", path=manifest_rel)
    if plugin.get("categoryId") not in OFFICIAL_CATEGORY_IDS:
        collector.add("PLUGIN_CATEGORY_INVALID", "categoryId is not one of the 12 official WorkBuddy category IDs", path=manifest_rel)

    expert_type = plugin.get("expertType")
    if expert_type not in ("agent", "team"):
        collector.add("PLUGIN_TYPE_INVALID", "expertType must be 'agent' or 'team'", path=manifest_rel)
        is_team = False
    else:
        is_team = expert_type == "team"

    agent_name = plugin.get("agentName")
    agent_name_ok = (
        isinstance(agent_name, str)
        and agent_name != "team-lead"
        and bool(AGENT_ID_RE.fullmatch(agent_name))
    )
    if not agent_name_ok:
        collector.add("PLUGIN_AGENT_NAME_INVALID", "agentName must be a non-generic business agent ID (never bare team-lead)", path=manifest_rel)

    if not _is_bilingual(plugin.get("displayName")):
        collector.add("PLUGIN_BILINGUAL_INVALID", "displayName must be a non-empty {en, zh} dict", path=manifest_rel)
    if not _is_bilingual(plugin.get("profession")):
        collector.add("PLUGIN_BILINGUAL_INVALID", "profession must be a non-empty {en, zh} dict", path=manifest_rel)
    if is_team and plugin.get("profession") != plugin.get("displayName"):
        collector.add("TEAM_PROFESSION_MISMATCH", "For team packages profession must equal displayName in both en and zh", path=manifest_rel)

    dd = plugin.get("displayDescription")
    if not isinstance(dd, dict) or set(dd.keys()) != {"en", "zh"}:
        collector.add("DISPLAY_DESCRIPTION_INVALID", "displayDescription must be a {en, zh} dict", path=manifest_rel)
    else:
        zh_val = dd.get("zh")
        en_val = dd.get("en")
        if not isinstance(en_val, str) or not en_val.strip():
            collector.add("DISPLAY_DESCRIPTION_EN_INVALID", "displayDescription.en must be non-empty", path=manifest_rel)
        if not isinstance(zh_val, str) or not CJK_RE.search(zh_val or ""):
            collector.add("DISPLAY_DESCRIPTION_ZH_INVALID", "displayDescription.zh must contain Chinese characters", path=manifest_rel)
        if isinstance(zh_val, str) and not (40 <= len(zh_val) <= 50):
            collector.add(
                "DISPLAY_DESCRIPTION_LENGTH",
                f"displayDescription.zh length must be between 40 and 50 characters (got {len(zh_val)})",
                path=manifest_rel,
            )

    tags = plugin.get("tags")
    if not isinstance(tags, list) or len(tags) != 3:
        collector.add("TAGS_INVALID", "tags must contain exactly 3 {en, zh} items", path=manifest_rel)
    else:
        tags_valid = all(_is_bilingual(item) for item in tags)
        zh_tags = [item["zh"] for item in tags if isinstance(item, dict) and isinstance(item.get("zh"), str)]
        if not tags_valid or len(zh_tags) != 3 or len(set(zh_tags)) != 3:
            collector.add("TAGS_INVALID", "tags items must be non-empty {en, zh} dicts with unique zh labels", path=manifest_rel)

    qp = plugin.get("quickPrompts")
    qp_valid = isinstance(qp, list) and len(qp) == 3 and all(_is_bilingual(item) for item in qp)
    if not qp_valid:
        collector.add("QUICK_PROMPTS_INVALID", "quickPrompts must contain exactly 3 non-empty {en, zh} dicts", path=manifest_rel)
    dip = plugin.get("defaultInitPrompt")
    if not _is_bilingual(dip) or not qp_valid or dip != qp[0]:
        collector.add("DEFAULT_PROMPT_MISMATCH", "defaultInitPrompt must equal quickPrompts[0] as a whole {en, zh} dict", path=manifest_rel)

    skills_decl = plugin.get("skills")
    expected_skills_decl = [f"./skills/{SKILL_NAME}"]
    if skills_decl != expected_skills_decl:
        collector.add("PLUGIN_SKILLS_INVALID", f"skills must be {expected_skills_decl}", path=manifest_rel)
    if isinstance(skills_decl, list):
        for entry in skills_decl:
            if isinstance(entry, str) and entry.startswith("./skills/") and _is_safe_rel(entry[2:]):
                skill_dir_rel = entry[2:]
                if not (expert_dir / Path(*skill_dir_rel.split("/")) / "SKILL.md").is_file():
                    collector.add("EXPERT_SKILL_MISSING", "Declared skill directory lacks SKILL.md", path=f"{skill_dir_rel}/SKILL.md")

    # Avatar auditing and uniqueness.
    raw_avatars: list[Any] = []
    top_expected = "avatars/team.png" if is_team else ("avatars/expert.png" if expert_type == "agent" else None)
    top_avatar = plugin.get("avatar")
    raw_avatars.append(top_avatar)
    _audit_avatar(expert_dir, top_avatar, collector, expected_rel=top_expected)

    # Declared agents vs agents/*.md.
    agents_decl = plugin.get("agents")
    declared_list: list[str] = []
    declared_stems_set: set[str] = set()
    if not isinstance(agents_decl, list) or not agents_decl:
        collector.add("AGENTS_DECLARATION_INVALID", "plugin.agents must be a non-empty list of ./agents/<id>.md paths", path=manifest_rel)
    else:
        for entry in agents_decl:
            ok = False
            stem = ""
            if isinstance(entry, str) and entry.startswith("./agents/") and entry.endswith(".md"):
                norm = entry[2:]
                if _is_safe_rel(norm) and PurePosixPath(norm).parent == PurePosixPath("agents") and entry == "./" + norm:
                    stem = PurePosixPath(norm).stem
                    ok = bool(stem)
            if not ok or stem in declared_stems_set:
                collector.add("AGENTS_DECLARATION_INVALID", "Each plugin.agents entry must be a unique normalized ./agents/<id>.md path", path=manifest_rel)
            else:
                declared_list.append(stem)
                declared_stems_set.add(stem)
        if declared_stems_set != md_stems:
            collector.add("AGENT_FILES_MISMATCH", "plugin.agents declared stems must equal agents/*.md filename stems", path=manifest_rel)

    # Solo package checks.
    if expert_type == "agent":
        if agent_name_ok and md_stems != {agent_name}:
            collector.add("AGENT_FILES_MISMATCH", "Solo expert agents/ must contain only its own <agentName>.md file", path="agents")
        for stem, fm in md_parsed.items():
            mt = fm.get("maxTurns")
            if not (isinstance(mt, int) and not isinstance(mt, bool) and mt == 80):
                collector.add("AGENT_MAX_TURNS_INVALID", f"Solo agent maxTurns must be 80 ({stem} has {mt})", path=f"agents/{stem}.md")

    # Main agent chain (4-way naming).
    main_md_stem: str | None = None
    main_fm_name: Any = None
    main_md_rel = ""
    if agent_name_ok:
        main_md_rel = f"agents/{agent_name}.md"
        main_file = expert_dir / "agents" / f"{agent_name}.md"
        if main_file.is_file():
            main_md_stem = main_file.stem
        else:
            collector.add("AGENT_MAIN_MD_MISSING", f"Main agent markdown {main_md_rel} is missing", path=main_md_rel)
        main_fm_name = md_parsed.get(agent_name, {}).get("name")

    if is_team:
        fourth_anchor = settings_data.get("agent") if isinstance(settings_data, dict) else None
    else:
        fourth_anchor = declared_list[0] if len(declared_list) == 1 else None
    if agent_name_ok:
        if any(v != agent_name for v in (main_md_stem, main_fm_name, fourth_anchor)):
            collector.add("NAME_4WAY_MISMATCH", "Main agent chain mismatch across agentName, MD stem, frontmatter name, and settings/declaration anchor", path=manifest_rel)
        if f"./agents/{agent_name}.md" not in (agents_decl if isinstance(agents_decl, list) else []):
            collector.add("AGENT_FILES_MISMATCH", "plugin.agents must declare ./agents/<agentName>.md for the main agent", path=manifest_rel)

    if is_team:
        # settings.json exact content.
        if not settings_exists:
            collector.add("SETTINGS_MISMATCH", "Team package requires settings.json at package root", path="settings.json")
        elif settings_data is None or set(settings_data.keys()) != {"agent"} or settings_data.get("agent") != agent_name:
            collector.add("SETTINGS_MISMATCH", "settings.json must be exactly {\"agent\": \"<agentName>\"}", path="settings.json")

        team_info = plugin.get("teamInfo")
        team_info_ok = (
            isinstance(team_info, dict)
            and isinstance(team_info.get("leadAgent"), str)
            and isinstance(team_info.get("memberAgents"), list)
            and all(isinstance(x, str) for x in team_info["memberAgents"])
        )
        if not team_info_ok:
            collector.add("TEAM_INFO_INVALID", "teamInfo must contain leadAgent string and memberAgents string list", path=manifest_rel)
            lead_ref: str | None = None
            member_agents: list[str] = []
        else:
            lead_ref = team_info["leadAgent"]
            member_agents = list(team_info["memberAgents"])

        members_val = plugin.get("members")
        if not isinstance(members_val, list):
            collector.add("MEMBERS_INVALID", "Team plugin.members must be a list of member dicts", path=manifest_rel)
            members_list: list[dict[str, Any]] = []
        else:
            members_list = [m for m in members_val if isinstance(m, dict)]
            if len(members_list) != len(members_val):
                collector.add("MEMBER_ENTRY_INVALID", "Every plugin.members item must be an object", path=manifest_rel)

        member_ids: list[str] = []
        non_lead_ids: list[str] = []
        leads: list[dict[str, Any]] = []
        for m in members_list:
            mid = m.get("id")
            role = m.get("role")
            entry_ok = (
                isinstance(mid, str)
                and bool(AGENT_ID_RE.fullmatch(mid))
                and _is_bilingual(m.get("displayName"))
                and _is_bilingual(m.get("profession"))
                and isinstance(m.get("avatar"), str)
                and role in ("lead", "member")
            )
            if not entry_ok:
                collector.add("MEMBER_ENTRY_INVALID", "members[] entries require id, displayName, profession, avatar, and role ('lead'/'member')", path=manifest_rel)
            if isinstance(mid, str) and AGENT_ID_RE.fullmatch(mid):
                member_ids.append(mid)
                if role == "member":
                    non_lead_ids.append(mid)
            if role == "lead":
                leads.append(m)
            raw_avatars.append(m.get("avatar"))

            m_av_rel = m.get("avatar")
            if isinstance(m_av_rel, str):
                _audit_avatar(expert_dir, m_av_rel, collector, expected_rel=None)

            if isinstance(mid, str) and mid in md_parsed:
                fm = md_parsed[mid]
                if m.get("displayName") != fm.get("displayName") or m.get("profession") != fm.get("profession"):
                    collector.add("MEMBER_PROFILE_MISMATCH", f"members[] displayName/profession differs from MD frontmatter for {mid}", path=f"agents/{mid}.md")
                mt = fm.get("maxTurns")
                expected_mt = 160 if role == "lead" else (50 if role == "member" else None)
                if expected_mt is not None and mt != expected_mt:
                    collector.add("AGENT_MAX_TURNS_INVALID", f"Member {mid} maxTurns must be {expected_mt} (got {mt})", path=f"agents/{mid}.md")
                # Member chain naming (id == stem == frontmatter name).
                if fm.get("name") != mid or Path(f"{mid}.md").stem != mid:
                    collector.add("TEAM_MEMBER_CHAIN_MISMATCH", f"Member chain naming mismatch for {mid}", path=f"agents/{mid}.md")
            elif isinstance(mid, str) and mid not in md_stems:
                collector.add("TEAM_MEMBER_CHAIN_MISMATCH", f"Member '{mid}' has no matching agents/<id>.md file", path=manifest_rel)

            if isinstance(mid, str):
                if role == "lead" and lead_ref != mid:
                    collector.add("TEAM_MEMBER_CHAIN_MISMATCH", "Lead member id does not equal teamInfo.leadAgent", path=manifest_rel)
                if role == "member" and mid not in member_agents:
                    collector.add("TEAM_MEMBER_CHAIN_MISMATCH", f"Member '{mid}' is missing from teamInfo.memberAgents", path=manifest_rel)

        # Uniqueness of all referenced avatar paths (top + members).
        avatar_strings = [a for a in raw_avatars if isinstance(a, str)]
        if len(avatar_strings) != len(set(avatar_strings)):
            collector.add("AVATAR_DUPLICATE_PATH", "Team avatar paths must not be shared between team and members or between members", path=manifest_rel)
        if len(set(avatar_strings)) != 5 or len(raw_avatars) != 5:
            collector.add("TEAM_AVATAR_SET_INVALID", "Team must reference exactly 5 distinct avatar paths (team.png plus 4 member avatars)", path=manifest_rel)

        member_ids_set = set(member_ids)
        if len(member_ids) != len(member_ids_set):
            collector.add("MEMBER_ID_DUPLICATE", "plugin.members contains duplicate member ids", path=manifest_rel)
        if len(leads) != 1:
            collector.add("TEAM_LEAD_COUNT_INVALID", "plugin.members must contain exactly one role='lead' entry", path=manifest_rel)

        lead_id = leads[0].get("id") if len(leads) == 1 else None
        if lead_id != agent_name or lead_ref != agent_name or (settings_data or {}).get("agent") != agent_name:
            collector.add("TEAM_LEAD_CHAIN_MISMATCH", "Lead chain requires settings.agent == teamInfo.leadAgent == plugin.agentName == lead member id", path=manifest_rel)

        if lead_id is not None and lead_id in member_agents:
            collector.add("TEAM_LEAD_IN_MEMBER_AGENTS", "teamInfo.memberAgents must not contain the lead agent id", path=manifest_rel)
        if len(member_agents) != len(set(member_agents)):
            collector.add("TEAM_MEMBER_AGENTS_DUPLICATE", "teamInfo.memberAgents contains duplicate ids", path=manifest_rel)
        if Counter(member_agents) != Counter(non_lead_ids):
            collector.add("TEAM_MEMBER_AGENTS_MISMATCH", "Counter(teamInfo.memberAgents) must equal Counter of non-lead members[].id", path=manifest_rel)
        if member_ids_set != md_stems or member_ids_set != declared_stems_set:
            collector.add("TEAM_MEMBER_FILE_SET_MISMATCH", "Set of members[].id must equal agents/*.md stems and plugin.agents stems", path=manifest_rel)

        # Collaboration prompt contracts.
        lead_text_key = agent_name if isinstance(agent_name, str) else ""
        lead_text = md_texts.get(lead_text_key, "")
        lead_rel_path = main_md_rel or manifest_rel
        required_lead_tokens = ["TeamCreate", "Agent", "subagent_type", "SendMessage"]
        for mid in member_ids:
            if mid not in required_lead_tokens:
                required_lead_tokens.append(mid)
        for token in required_lead_tokens:
            if token not in lead_text:
                collector.add("LEAD_PROTOCOL_MISSING", f"Lead prompt is missing required collaboration token '{token}'", path=lead_rel_path)
        for m in members_list:
            if m.get("role") == "member" and isinstance(m.get("id"), str):
                mid = m["id"]
                if "SendMessage" not in md_texts.get(mid, ""):
                    collector.add("MEMBER_PROTOCOL_MISSING", f"Member prompt for {mid} must instruct SendMessage reporting to lead", path=f"agents/{mid}.md")

    # For non-team packages that still reference extra avatars in raw_avatars, ensure all were audited.
    if not is_team and len(raw_avatars) > 1:
        for extra in raw_avatars[1:]:
            _audit_avatar(expert_dir, extra, collector, expected_rel=None)


def _zip_name_error(filename: str) -> str:
    if not filename or "\x00" in filename:
        return "empty or NUL-containing entry name"
    if filename.startswith("/") or filename.startswith("\\"):
        return "absolute entry path is forbidden"
    if "\\" in filename:
        return "backslash path separators are forbidden"
    if ":" in filename:
        return "drive letters or colons are forbidden"
    parts = filename.split("/")
    if ".." in parts or "." in parts:
        return "dot or parent path segments are forbidden"
    if any(part == "" for part in parts[:-1]) or parts[-1] == "":
        return "empty path segment or unsupported directory entry"
    return ""


def _validate_zip(zip_path: Path, source_dir: Path):
    from tools.package_validator.api import ValidationReport

    _require_path(zip_path, "zip_path")
    _require_path(source_dir, "source_dir")
    target = _safe_target(Path(zip_path).stem, "archive")
    collector = _Collector()

    zip_exists = zip_path.is_file()
    src_exists = source_dir.is_dir()
    if not zip_exists:
        collector.add("ZIP_NOT_FOUND", "ZIP archive does not exist")
    if not src_exists:
        collector.add("SOURCE_NOT_FOUND", "Source directory for ZIP comparison does not exist")
    if not zip_exists or not src_exists:
        return ValidationReport.from_findings("zip", target, collector.findings, checked_files=0)

    expected_files = package_files(source_dir)
    expected_prefix = f"{source_dir.name}/"
    zip_rel_entries: list[str] = []
    seen_names: set[str] = set()
    seen_raw_names: set[str] = set()
    duplicate_found = False

    try:
        with zipfile.ZipFile(zip_path, mode="r") as zf:
            infos = zf.infolist()
            for info in infos:
                fn = info.filename
                raw_fn = getattr(info, "orig_filename", fn)
                if not isinstance(raw_fn, str):
                    raw_fn = fn
                if fn in seen_names or raw_fn in seen_raw_names:
                    duplicate_found = True
                seen_names.add(fn)
                seen_raw_names.add(raw_fn)
                if info.is_dir():
                    collector.add("ZIP_ENTRY_TYPE_INVALID", "ZIP must contain file entries only (no directory entries)", path="")
                    continue
                # Python's ZipInfo normalizes os.sep inside .filename on Windows; inspect raw orig_filename too
                # so literal backslash entries are always rejected cross-platform.
                name_err = _zip_name_error(raw_fn) or _zip_name_error(fn)
                if name_err:
                    collector.add("ZIP_ENTRY_NAME_INVALID", f"Invalid ZIP entry name: {name_err}", path="")
                    continue
                if not fn.startswith(expected_prefix):
                    collector.add("ZIP_TOP_LEVEL_MISMATCH", f"Every ZIP entry must start with '{expected_prefix}'", path="")
                    continue
                rel = fn[len(expected_prefix) :]
                if not _is_safe_rel(rel):
                    collector.add("ZIP_ENTRY_NAME_INVALID", "ZIP entry relative path is unsafe", path="")
                    continue
                zip_rel_entries.append(rel)
                collector.checked.add(rel)

                data: bytes | None = None
                try:
                    data = zf.read(info)
                except (zipfile.BadZipFile, RuntimeError, EOFError, OSError, zlib.error, ValueError):
                    collector.add("ZIP_CRC_MISMATCH", f"ZIP entry failed CRC or decompression check: {rel}", path=rel)
                    continue
                except Exception:
                    collector.add("ZIP_CRC_MISMATCH", f"ZIP entry could not be read: {rel}", path=rel)
                    continue

                if len(data) != info.file_size or (zlib.crc32(data) & 0xFFFFFFFF) != info.CRC:
                    collector.add("ZIP_CRC_MISMATCH", f"ZIP entry CRC or uncompressed size mismatch: {rel}", path=rel)

                src_path = expected_files.get(rel)
                if src_path is None or not src_path.is_file():
                    collector.add("ZIP_FILE_SET_MISMATCH", f"ZIP entry has no matching source file: {rel}", path=rel)
                else:
                    try:
                        src_bytes = src_path.read_bytes()
                    except OSError:
                        collector.add("SOURCE_READ_FAILED", f"Source file could not be read for comparison: {rel}", path=rel)
                    else:
                        if data != src_bytes:
                            collector.add("ZIP_BYTES_DIFFER", f"ZIP entry bytes differ from source file despite valid structure: {rel}", path=rel)

                if PurePosixPath(rel).suffix.lower() in ZIP_TEXT_SUFFIXES and b"\r" in data:
                    collector.add("ZIP_CR_FORBIDDEN", f"Text entry inside ZIP contains CR bytes: {rel}", path=rel)

            zip_rel_set = set(zip_rel_entries)
            expected_set = set(expected_files.keys())
            if duplicate_found or zip_rel_set != expected_set or len(zip_rel_entries) != len(zip_rel_set):
                missing_count = len(expected_set - zip_rel_set)
                extra_count = len(zip_rel_set - expected_set)
                collector.add(
                    "ZIP_FILE_SET_MISMATCH",
                    f"ZIP file set differs from source package files (missing={missing_count}, extra={extra_count}, duplicates={duplicate_found or len(zip_rel_entries) != len(zip_rel_set)})",
                    path="",
                )
    except (zipfile.BadZipFile, RuntimeError, EOFError, OSError, zlib.error, ValueError):
        collector.add("ZIP_INVALID", "ZIP archive is corrupt or unreadable")
    except Exception:
        collector.add("ZIP_INVALID", "ZIP archive could not be inspected safely")

    return ValidationReport.from_findings("zip", target, collector.findings, checked_files=len(collector.checked))


def build_deterministic_zip_bytes(staged_dir: Path) -> bytes:
    """Build deterministic single-top-level-directory ZIP bytes in memory."""

    files = package_files(staged_dir)
    top_name = staged_dir.name
    buffer = io.BytesIO()
    with zipfile.ZipFile(
        buffer,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as zf:
        entries: list[tuple[str, bytes]] = []
        for rel, path in files.items():
            arcname = f"{top_name}/{rel}"
            entries.append((arcname, path.read_bytes()))
        entries.sort(key=lambda item: item[0])
        for arcname, data in entries:
            info = zipfile.ZipInfo(arcname, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def _copy_filtered_tree(src: Path, dst: Path) -> None:
    ignore = shutil.ignore_patterns(
        ".git",
        "__pycache__",
        "*.pyc",
        ".DS_Store",
        "Thumbs.db",
        ".gitkeep",
        ".pytest_cache",
        "*.tmp",
        ".workbuddy-build",
        ".mypy_cache",
        ".ruff_cache",
    )
    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)


def _build_packages(repo_root: Path, output_dir: Path, *, codebuddy_compat: bool = False):
    from tools.package_validator.api import BuildResult, BuiltPackage

    _require_path(repo_root, "repo_root")
    _require_path(output_dir, "output_dir")
    if not isinstance(codebuddy_compat, bool):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "codebuddy_compat must be a bool")

    repo = repo_root.resolve()
    if not repo.is_dir():
        raise ForgeError(ErrorCode.INPUT_NOT_FOUND, "repo_root directory does not exist")

    src_tree = repo / "src"
    skill_source = repo / "skills" / SKILL_NAME
    solo_source = repo / "experts" / SOLO_NAME
    team_source = repo / "experts" / TEAM_NAME
    for required in (src_tree / "cli.py", skill_source / "SKILL.md", solo_source, team_source):
        if not required.exists():
            raise ForgeError(ErrorCode.INPUT_NOT_FOUND, f"Required repository build input is missing: {required.name}")

    output_dir.mkdir(parents=True, exist_ok=True)
    reports_list = []
    packages: list[BuiltPackage] = []

    specs = [
        ("skill", SKILL_NAME, skill_source),
        ("expert", SOLO_NAME, solo_source),
        ("expert", TEAM_NAME, team_source),
    ]

    with tempfile.TemporaryDirectory(prefix="shopcard-pkg-stage-") as tmp:
        staging_root = Path(tmp) / "staging"
        staging_root.mkdir(parents=True, exist_ok=True)

        # 1. Standalone skill with embedded src runtime.
        staged_skill = staging_root / SKILL_NAME
        _copy_filtered_tree(skill_source, staged_skill)
        _copy_filtered_tree(src_tree, staged_skill / "src")

        staged_experts: list[tuple[str, str, Path]] = []
        for kind, name, source in specs[1:]:
            staged_expert = staging_root / name
            _copy_filtered_tree(source, staged_expert)
            _copy_filtered_tree(staged_skill, staged_expert / "skills" / SKILL_NAME)
            if codebuddy_compat:
                wb_plugin = staged_expert / ".workbuddy-plugin" / "plugin.json"
                cb_plugin = staged_expert / ".codebuddy-plugin" / "plugin.json"
                atomic_write_bytes(cb_plugin, wb_plugin.read_bytes())
            staged_experts.append((kind, name, staged_expert))

        staged_all = [("skill", SKILL_NAME, staged_skill)] + staged_experts
        dir_reports = []
        for kind, _name, staged_dir in staged_all:
            rep = _validate_skill(staged_dir) if kind == "skill" else _validate_expert(staged_dir)
            dir_reports.append(rep)

        # Build all three deterministic ZIPs atomically into output_dir.
        zip_paths: dict[str, Path] = {}
        for kind, name, staged_dir in staged_all:
            zip_path = output_dir / f"{name}.zip"
            zip_bytes = build_deterministic_zip_bytes(staged_dir)
            atomic_write_bytes(zip_path, zip_bytes)
            zip_paths[name] = zip_path

        # Run full ZIP + directory validation with zip_path supplied.
        zip_reports = []
        for kind, name, staged_dir in staged_all:
            zp = zip_paths[name]
            rep = _validate_skill(staged_dir, zip_path=zp) if kind == "skill" else _validate_expert(staged_dir, zip_path=zp)
            zip_reports.append(rep)

        reports_list.extend(dir_reports)
        reports_list.extend(zip_reports)

        for idx, (kind, name, _staged_dir) in enumerate(staged_all):
            zp = zip_paths[name]
            zip_bytes = zp.read_bytes()
            valid = dir_reports[idx].valid and zip_reports[idx].valid
            packages.append(
                BuiltPackage(
                    kind=kind,
                    name=name,
                    zip_rel_path=f"{name}.zip",
                    sha256=hashlib.sha256(zip_bytes).hexdigest(),
                    size_bytes=len(zip_bytes),
                    valid=valid,
                )
            )

    packages_tuple = tuple(packages)
    ok = bool(packages_tuple) and all(p.valid for p in packages_tuple)
    return BuildResult(
        output_dir_name=Path(output_dir).name or "packages",
        packages=packages_tuple,
        reports=tuple(reports_list),
        ok=ok,
    )


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="package_validator", allow_abbrev=False, description="Validate and build WorkBuddy skill/expert packages.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_skill = sub.add_parser("skill", allow_abbrev=False, help="Validate an assembled skill directory.")
    p_skill.add_argument("--path", type=Path, required=True)
    p_skill.add_argument("--zip", dest="zip_path", type=Path, default=None)

    p_expert = sub.add_parser("expert", allow_abbrev=False, help="Validate an assembled expert directory.")
    p_expert.add_argument("--path", type=Path, required=True)
    p_expert.add_argument("--zip", dest="zip_path", type=Path, default=None)

    p_zip = sub.add_parser("zip", allow_abbrev=False, help="Validate a ZIP against its staged source directory.")
    p_zip.add_argument("--zip", dest="zip_path", type=Path, required=True)
    p_zip.add_argument("--source", type=Path, required=True)

    p_build = sub.add_parser("build", allow_abbrev=False, help="Assemble, validate, and build all three deterministic ZIPs.")
    p_build.add_argument("--repo-root", type=Path, required=True)
    p_build.add_argument("--out-dir", type=Path, required=True)
    p_build.add_argument("--codebuddy-compat", action="store_true")
    return parser


def _main(argv: Sequence[str] | None = None) -> int:
    parser = _build_cli_parser()
    try:
        ns = parser.parse_args(list(argv) if argv is not None else None)
        if ns.command == "skill":
            report = _validate_skill(ns.path, zip_path=ns.zip_path)
            sys.stdout.write(canonical_json_text(report.to_dict()))
            return 0 if report.valid else EXIT_PACKAGE_VALIDATION
        if ns.command == "expert":
            report = _validate_expert(ns.path, zip_path=ns.zip_path)
            sys.stdout.write(canonical_json_text(report.to_dict()))
            return 0 if report.valid else EXIT_PACKAGE_VALIDATION
        if ns.command == "zip":
            report = _validate_zip(ns.zip_path, source_dir=ns.source)
            sys.stdout.write(canonical_json_text(report.to_dict()))
            return 0 if report.valid else EXIT_PACKAGE_VALIDATION
        if ns.command == "build":
            result = _build_packages(ns.repo_root, ns.out_dir, codebuddy_compat=ns.codebuddy_compat)
            sys.stdout.write(canonical_json_text(result.to_dict()))
            return 0 if result.ok else EXIT_PACKAGE_VALIDATION
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"Unknown validator subcommand: {ns.command}")
    except ForgeError as err:
        line = json.dumps(err.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        sys.stderr.write(line.replace("\r\n", "\n") + "\n")
        return err.exit_code
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code
        return 0 if exc.code is None else 2

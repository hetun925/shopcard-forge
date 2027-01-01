"""Repository hygiene gate: UTF-8 LF, no emails, no personal absolute paths."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

SKIP_DIR_NAMES = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "out",
    "build",
    "dist",
    ".ci-dist",
    ".workbuddy-build",
    "node_modules",
}

BINARY_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".ico",
    ".zip",
    ".ttf",
    ".ttc",
    ".otf",
    ".woff",
    ".woff2",
}

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+" + chr(64) + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_DRIVE_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:" + r"[\\/]")
_MAC_HOME_RE = re.compile(re.escape("/" + "Users" + "/") + r"[^\s\"'<>]+")
_LINUX_HOME_RE = re.compile(re.escape("/" + "home" + "/") + r"[A-Za-z0-9._-]+/")


@dataclass(frozen=True, slots=True)
class HygieneViolation:
    rel_path: str
    rule: str
    line: int

    def to_dict(self) -> dict:
        return {"path": self.rel_path, "rule": self.rule, "line": self.line}


def _line_number(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _is_skipped(path: Path, root: Path) -> bool:
    rel_parts = path.relative_to(root).parts
    # In a git worktree, .git is a text gitfile pointing to the real gitdir;
    # in a normal clone it is a directory. Never scan .git itself or its contents.
    if ".git" in rel_parts:
        return True
    for part in rel_parts[:-1]:
        if part in SKIP_DIR_NAMES or part.endswith(".egg-info"):
            return True
    return False


def scan_repository(root: Path = REPO_ROOT) -> tuple[HygieneViolation, ...]:
    root_resolved = Path(root).resolve()
    violations: list[HygieneViolation] = []
    for path in sorted(root_resolved.rglob("*"), key=lambda p: p.as_posix()):
        if not path.is_file() or _is_skipped(path, root_resolved):
            continue
        rel = path.relative_to(root_resolved).as_posix()
        suffix = path.suffix.lower()
        if suffix in BINARY_SUFFIXES:
            continue
        raw = path.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            violations.append(HygieneViolation(rel, "UTF8_BOM_FORBIDDEN", 1))
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            if suffix or path.name in ("LICENSE",):
                violations.append(HygieneViolation(rel, "NON_UTF8_FILE", 1))
            continue
        if b"\r" in raw:
            violations.append(HygieneViolation(rel, "CR_LINE_ENDING_FORBIDDEN", _line_number(text, raw.find(b"\r"))))
        if raw and not raw.endswith(b"\n"):
            violations.append(HygieneViolation(rel, "MISSING_FINAL_NEWLINE", text.count("\n") + 1))
        for line_no, line in enumerate(text.split("\n"), start=1):
            if line.endswith(" ") or line.endswith("\t"):
                violations.append(HygieneViolation(rel, "TRAILING_WHITESPACE", line_no))
                break
        checks = (
            ("EMAIL_LITERAL_FORBIDDEN", _EMAIL_RE),
            ("ABSOLUTE_DRIVE_PATH_FORBIDDEN", _DRIVE_RE),
            ("PERSONAL_HOME_PATH_FORBIDDEN", _MAC_HOME_RE),
            ("PERSONAL_HOME_PATH_FORBIDDEN", _LINUX_HOME_RE),
        )
        for rule, regex in checks:
            match = regex.search(text)
            if match is not None:
                violations.append(HygieneViolation(rel, rule, _line_number(text, match.start())))
    return tuple(violations)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check LF, UTF-8, no emails, and no personal absolute paths.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    ns = parser.parse_args(argv)
    violations = scan_repository(ns.root)
    payload = {
        "ok": not violations,
        "scanned_root_name": Path(ns.root).name,
        "violation_count": len(violations),
        "violations": [item.to_dict() for item in violations],
    }
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    sys.stdout.write(text.replace("\r\n", "\n"))
    return 0 if not violations else 2


if __name__ == "__main__":
    raise SystemExit(main())

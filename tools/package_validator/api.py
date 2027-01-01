"""Frozen API and report structures for package_validator. Owned by feat/skill-docs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from src.contracts.checks import check_int, check_sha256, check_str
from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.serialization import dataclass_to_dict
from tools.package_validator._engine import (
    _build_packages,
    _main,
    _validate_expert,
    _validate_skill,
    _validate_zip,
)


@dataclass(frozen=True, slots=True)
class ValidationFinding:
    code: str
    message: str
    path: str = ""
    severity: str = "error"

    def __post_init__(self) -> None:
        check_str(self.code, "code", min_len=1, max_len=64)
        check_str(self.message, "message", min_len=1, max_len=500)
        check_str(self.path, "path", min_len=0, max_len=300)
        if self.severity not in ("error", "warning"):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "Finding severity must be error or warning")

    def to_dict(self) -> dict:
        return dataclass_to_dict(self)


@dataclass(frozen=True, slots=True)
class ValidationReport:
    package_kind: str
    target: str
    valid: bool
    errors: tuple[ValidationFinding, ...] = ()
    warnings: tuple[ValidationFinding, ...] = ()
    checked_files: int = 0

    def __post_init__(self) -> None:
        check_str(self.package_kind, "package_kind", min_len=1, max_len=32)
        check_str(self.target, "target", min_len=1, max_len=200)
        check_int(self.checked_files, "checked_files", min_value=0)
        if self.valid != (len(self.errors) == 0):
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "ValidationReport.valid must equal (no errors)")

    @classmethod
    def from_findings(
        cls,
        package_kind: str,
        target: str,
        findings: Sequence[ValidationFinding],
        *,
        checked_files: int = 0,
    ) -> ValidationReport:
        materialized = tuple(findings)
        errors = tuple(item for item in materialized if item.severity == "error")
        warnings = tuple(item for item in materialized if item.severity == "warning")
        return cls(
            package_kind=package_kind,
            target=target,
            valid=not errors,
            errors=errors,
            warnings=warnings,
            checked_files=checked_files,
        )

    def to_dict(self) -> dict:
        return dataclass_to_dict(self)


@dataclass(frozen=True, slots=True)
class BuiltPackage:
    kind: str
    name: str
    zip_rel_path: str
    sha256: str
    size_bytes: int
    valid: bool

    def __post_init__(self) -> None:
        check_str(self.kind, "kind", min_len=1, max_len=32)
        check_str(self.name, "name", min_len=1, max_len=80)
        check_str(self.zip_rel_path, "zip_rel_path", min_len=1, max_len=200)
        check_sha256(self.sha256, "sha256")
        check_int(self.size_bytes, "size_bytes", min_value=1)

    def to_dict(self) -> dict:
        return dataclass_to_dict(self)


@dataclass(frozen=True, slots=True)
class BuildResult:
    output_dir_name: str
    packages: tuple[BuiltPackage, ...] = ()
    reports: tuple[ValidationReport, ...] = ()
    ok: bool = False

    def __post_init__(self) -> None:
        check_str(self.output_dir_name, "output_dir_name", min_len=1, max_len=200)
        expected_ok = bool(self.packages) and all(item.valid for item in self.packages)
        if self.ok != expected_ok:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, "BuildResult.ok must equal all(p.valid)")

    def to_dict(self) -> dict:
        return dataclass_to_dict(self)


def validate_skill(skill_dir: Path, *, zip_path: Path | None = None) -> ValidationReport:
    return _validate_skill(skill_dir, zip_path=zip_path)


def validate_expert(expert_dir: Path, *, zip_path: Path | None = None) -> ValidationReport:
    return _validate_expert(expert_dir, zip_path=zip_path)


def validate_zip(zip_path: Path, *, source_dir: Path) -> ValidationReport:
    return _validate_zip(zip_path, source_dir=source_dir)


def build_packages(
    repo_root: Path,
    output_dir: Path,
    *,
    codebuddy_compat: bool = False,
) -> BuildResult:
    return _build_packages(repo_root, output_dir, codebuddy_compat=codebuddy_compat)


def main(argv: Sequence[str] | None = None) -> int:
    return _main(argv)

"""Offline preview bundle and write result contracts."""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass

from src.contracts.checks import check_int, check_sha256, check_str
from src.contracts.compliance import ComplianceReport
from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.io import sha256_bytes
from src.contracts.render import SuiteRenderResult
from src.contracts.serialization import ContractSerializable, coerce_fields


@dataclass(frozen=True, slots=True)
class EmbeddedAsset(ContractSerializable):
    artifact_id: str
    mime_type: str
    data_base64: str
    sha256: str

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.artifact_id, "artifact_id", min_len=1, max_len=64)
        if self.mime_type != "image/png":
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "EmbeddedAsset mime_type must be image/png")
        if not isinstance(self.data_base64, str) or not self.data_base64:
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "data_base64 must be a non-empty string")
        try:
            raw = base64.b64decode(self.data_base64.encode("ascii"), validate=True)
        except (ValueError, binascii.Error, UnicodeEncodeError) as exc:
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "data_base64 is not canonical base64") from exc
        if base64.b64encode(raw).decode("ascii") != self.data_base64:
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "data_base64 is not canonical padded base64")
        check_sha256(self.sha256, "sha256")
        if sha256_bytes(raw) != self.sha256.lower():
            raise ForgeError(ErrorCode.MANIFEST_INVALID, "Embedded asset bytes do not match declared sha256")
        object.__setattr__(self, "sha256", self.sha256.lower())


@dataclass(frozen=True, slots=True)
class PreviewBundle(ContractSerializable):
    page_title: str
    manifest: SuiteRenderResult
    report: ComplianceReport | None
    assets: tuple[EmbeddedAsset, ...]
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_str(self.page_title, "page_title", min_len=1, max_len=120)
        check_str(self.schema_version, "schema_version", pattern=r"^1\.0\.0$")
        expected_ids = tuple(item.artifact_id for item in self.manifest.artifacts)
        actual_ids = tuple(item.artifact_id for item in self.assets)
        if actual_ids != expected_ids:
            raise ForgeError(
                ErrorCode.MANIFEST_INVALID,
                "Preview assets must match manifest artifacts in the exact same order",
                details={"expected_count": len(expected_ids), "actual_count": len(actual_ids)},
            )


@dataclass(frozen=True, slots=True)
class PreviewWriteResult(ContractSerializable):
    html_rel_path: str
    artifact_count: int
    embedded_report: bool
    sha256_html: str

    def __post_init__(self) -> None:
        coerce_fields(self)
        check_int(self.artifact_count, "artifact_count", min_value=0)
        check_sha256(self.sha256_html, "sha256_html")
        object.__setattr__(self, "sha256_html", self.sha256_html.lower())

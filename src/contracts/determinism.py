"""Seed derivation and canonical ordering helpers for reproducible outputs."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from src.contracts.enums import KIND_ORDER, RATIO_ORDER, ArtifactKind, AspectRatio
from src.contracts.errors import ErrorCode, ForgeError

MIN_SEED = 0
MAX_SEED = 2**63 - 1


def validate_seed(seed: int) -> int:
    if isinstance(seed, bool) or not isinstance(seed, int) or not (MIN_SEED <= seed <= MAX_SEED):
        raise ForgeError(
            ErrorCode.INVALID_SEED,
            f"Seed must be an integer in [{MIN_SEED}, {MAX_SEED}]",
            details={"seed": seed if isinstance(seed, (int, str)) else str(seed)},
        )
    return seed


def derive_seed(base_seed: int, namespace: str, index: int = 0) -> int:
    validate_seed(base_seed)
    if not isinstance(namespace, str) or not namespace:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "Seed namespace must be a non-empty string")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "Seed index must be a non-negative integer")
    material = f"{base_seed}:{namespace}:{index}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def ratio_slug(ratio: AspectRatio | str) -> str:
    try:
        value = ratio if isinstance(ratio, AspectRatio) else AspectRatio(ratio)
    except ValueError as exc:
        raise ForgeError(ErrorCode.UNKNOWN_ASPECT_RATIO, f"Unsupported aspect ratio: {ratio}") from exc
    return "1x1" if value is AspectRatio.R1_1 else "3x4"


def canonical_ratios(values: Iterable[AspectRatio | str]) -> tuple[AspectRatio, ...]:
    materialized = list(values)
    if not materialized:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "At least one aspect ratio is required")
    converted: set[AspectRatio] = set()
    for item in materialized:
        try:
            converted.add(item if isinstance(item, AspectRatio) else AspectRatio(item))
        except ValueError as exc:
            raise ForgeError(
                ErrorCode.UNKNOWN_ASPECT_RATIO,
                f"Unsupported aspect ratio: {item!r} (expected 1:1 or 3:4)",
                details={"ratio": str(item)},
            ) from exc
    return tuple(r for r in RATIO_ORDER if r in converted)


def canonical_kinds(values: Iterable[ArtifactKind | str]) -> tuple[ArtifactKind, ...]:
    materialized = list(values)
    if not materialized:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "At least one artifact kind is required")
    converted: set[ArtifactKind] = set()
    for item in materialized:
        try:
            converted.add(item if isinstance(item, ArtifactKind) else ArtifactKind(item))
        except ValueError as exc:
            raise ForgeError(
                ErrorCode.INVALID_ARGUMENT,
                f"Unsupported artifact kind: {item!r}",
                details={"kind": str(item)},
            ) from exc
    return tuple(k for k in KIND_ORDER if k in converted)


def artifact_id_for(kind: ArtifactKind | str, ratio: AspectRatio | str) -> str:
    try:
        kind_value = kind if isinstance(kind, ArtifactKind) else ArtifactKind(kind)
    except ValueError as exc:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"Unsupported artifact kind: {kind}") from exc
    return f"{kind_value.value}-{ratio_slug(ratio)}"

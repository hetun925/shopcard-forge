"""Integer rectangle primitives and deterministic rounding."""

from __future__ import annotations

import math
from dataclasses import dataclass

from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.serialization import ContractSerializable, coerce_fields


def round_half_up(value: float) -> int:
    """Deterministic round-half-up (never Python's bankers rounding)."""
    if not math.isfinite(value):
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, "Cannot round non-finite value")
    return int(math.floor(value + 0.5))


@dataclass(frozen=True, slots=True)
class Rect(ContractSerializable):
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        coerce_fields(self)
        for name in ("x", "y", "width", "height"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"Rect.{name} must be int")
        if self.width < 0 or self.height < 0:
            raise ForgeError(ErrorCode.INVALID_ARGUMENT, "Rect width/height must be >= 0")

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def is_inside(self, outer: Rect) -> bool:
        return (
            self.x >= outer.x
            and self.y >= outer.y
            and self.right <= outer.right
            and self.bottom <= outer.bottom
        )

    def intersection_area(self, other: Rect) -> int:
        overlap_w = max(0, min(self.right, other.right) - max(self.x, other.x))
        overlap_h = max(0, min(self.bottom, other.bottom) - max(self.y, other.y))
        return overlap_w * overlap_h

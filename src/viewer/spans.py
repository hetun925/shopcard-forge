"""Deterministic merging of highlight intervals shared with the front-end."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _raw_bounds(span: Any) -> tuple[Any, Any] | None:
    if isinstance(span, Mapping):
        if "start" not in span or "end" not in span:
            return None
        return span["start"], span["end"]
    if isinstance(span, (tuple, list)):
        if len(span) < 2:
            return None
        return span[0], span[1]
    if hasattr(span, "start") and hasattr(span, "end"):
        return getattr(span, "start"), getattr(span, "end")
    return None


def merge_highlight_spans(spans: Any, text_length: int) -> tuple[tuple[int, int], ...]:
    """Clamp intervals to ``[0, text_length]`` and merge overlapping/adjacent ones.

    Accepts mappings with ``start``/``end``, two-item sequences, or objects exposing
    ``start``/``end`` attributes (such as ``TextSpan``). Returns sorted, non-overlapping
    ``(start, end)`` pairs as a tuple; empty or invalid input yields ``()``.
    """
    try:
        limit = max(0, int(text_length))
    except (TypeError, ValueError, OverflowError):
        return ()
    if limit == 0 or spans is None or isinstance(spans, (str, bytes, Mapping)):
        return ()
    try:
        iterator = iter(spans)
    except TypeError:
        return ()

    normalized: list[tuple[int, int]] = []
    for item in iterator:
        bounds = _raw_bounds(item)
        if bounds is None:
            continue
        try:
            s = max(0, int(bounds[0]))
            e = min(limit, int(bounds[1]))
        except (TypeError, ValueError, OverflowError):
            continue
        if e > s:
            normalized.append((s, e))

    normalized.sort(key=lambda pair: (pair[0], pair[1]))
    merged: list[tuple[int, int]] = []
    for s, e in normalized:
        if merged and s <= merged[-1][1]:
            last_s, last_e = merged[-1]
            merged[-1] = (last_s, max(last_e, e))
        else:
            merged.append((s, e))
    return tuple(merged)

"""Pure JSON-to-HTML escaping helpers for the offline preview payload."""

from __future__ import annotations

import json
from typing import Any

from src.viewer.spans import merge_highlight_spans

__all__ = ["escape_json_for_html", "merge_highlight_spans"]


def escape_json_for_html(obj: Any) -> str:
    """Serialize JSON so it is safe inside an HTML data block and round-trips exactly.

    Escapes ``&``, ``<``, ``>`` and the JavaScript line/paragraph separators U+2028
    and U+2029 as ``\\uXXXX`` sequences. No literal ``<`` can appear in the result.
    """
    text = json.dumps(obj, ensure_ascii=False, allow_nan=False)
    return (
        text.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )

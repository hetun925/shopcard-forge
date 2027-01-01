"""Strict, zero-dependency YAML frontmatter subset parser.

Supported grammar (LF only, no tabs, no BOM):
- Line 1 is exactly ``---`` and a later standalone ``---`` closes frontmatter.
- Top-level ``key: value`` with exactly one space after the colon and a non-empty value.
- Nested mappings introduced by ``key:`` with 2-space (and 4-space for level two) keys.
- Block string lists ``key:`` followed by ``  - "..."`` items.
- Inline JSON string lists ``["a", "b"]``, JSON double-quoted strings, ``true``/``false``, integers.
- Plain strings only when they contain no ``:`` or ``#`` and start with no YAML special character.

Errors never echo raw file contents or local filesystem paths.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(?: (.*))?$")
_INT_RE = re.compile(r"^-?(?:0|[1-9][0-9]*)$")
_PLAIN_FORBIDDEN_START = set("!&*@`%?,{}[]|>'\"#")


class FrontmatterError(ValueError):
    """Structured parse error with 1-based line/column and optional key name."""

    def __init__(
        self,
        detail: str,
        *,
        line: int = 1,
        column: int = 1,
        key: str = "",
    ) -> None:
        self.detail = str(detail)
        self.line = max(1, int(line))
        self.column = max(1, int(column))
        self.key = key if isinstance(key, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key or "") else ""
        location = f"line {self.line}, column {self.column}"
        if self.key:
            location += f", key '{self.key}'"
        super().__init__(f"Frontmatter syntax error at {location}: {self.detail}")

    def __str__(self) -> str:
        return (
            f"Frontmatter syntax error at line {self.line}, column {self.column}"
            + (f", key '{self.key}'" if self.key else "")
            + f": {self.detail}"
        )


@dataclass(frozen=True, slots=True)
class FrontmatterResult:
    data: dict[str, Any]
    body: str
    end_line: int


def _leading_spaces(raw: str) -> int:
    return len(raw) - len(raw.lstrip(" "))


def _parse_value_token(token: str, *, line: int, column: int, key: str) -> Any:
    if token == "" or token.startswith(" ") or token.endswith(" "):
        raise FrontmatterError("value must be non-empty with no leading or trailing spaces", line=line, column=column, key=key)
    if token[0] in ("|", ">"):
        raise FrontmatterError("block scalars ('|' and '>') are forbidden; use a double-quoted string", line=line, column=column, key=key)
    if token.startswith("["):
        try:
            value = json.loads(token)
        except (json.JSONDecodeError, ValueError) as exc:
            raise FrontmatterError("inline list must be a valid JSON array of strings", line=line, column=column, key=key) from exc
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise FrontmatterError("inline list must contain string elements only", line=line, column=column, key=key)
        return value
    if token.startswith('"'):
        try:
            value = json.loads(token)
        except (json.JSONDecodeError, ValueError) as exc:
            raise FrontmatterError('double-quoted string must use strict JSON escaping', line=line, column=column, key=key) from exc
        if not isinstance(value, str):
            raise FrontmatterError("quoted value must decode to a string", line=line, column=column, key=key)
        return value
    if token.startswith("'"):
        raise FrontmatterError("single-quoted strings are not supported; use double quotes", line=line, column=column, key=key)
    if ":" in token or "#" in token:
        raise FrontmatterError("strings containing ':' or '#' must be wrapped in double quotes", line=line, column=column, key=key)
    if token[0] in _PLAIN_FORBIDDEN_START or token.startswith("- "):
        raise FrontmatterError("strings with special leading characters must be double-quoted", line=line, column=column, key=key)
    if token == "true":
        return True
    if token == "false":
        return False
    if _INT_RE.fullmatch(token):
        return int(token)
    if token in ("~", "null", "Null", "NULL"):
        raise FrontmatterError("null literals are not supported in frontmatter strings", line=line, column=column, key=key)
    return token


class _Parser:
    def __init__(self, entries: list[tuple[int, str]]) -> None:
        self.entries = entries

    def parse_mapping(self, indent: int, pos: int) -> tuple[dict[str, Any], int]:
        result: dict[str, Any] = {}
        count = len(self.entries)
        while pos < count:
            line_no, raw = self.entries[pos]
            leading = _leading_spaces(raw)
            if leading < indent:
                break
            if leading > indent:
                raise FrontmatterError(
                    f"unexpected indentation ({leading} spaces; expected {indent})",
                    line=line_no,
                    column=1,
                )
            content = raw[indent:]
            match = _KEY_RE.match(content)
            if not match:
                key_hint = content.split(":", 1)[0] if ":" in content else ""
                raise FrontmatterError(
                    "expected 'key: value' (exactly one space after colon) or 'key:' block header",
                    line=line_no,
                    column=indent + 1,
                    key=key_hint if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key_hint or "") else "",
                )
            key, token = match.group(1), match.group(2)
            if key in result:
                raise FrontmatterError("duplicate mapping key", line=line_no, column=indent + 1, key=key)
            if token is not None:
                value_column = indent + len(key) + 3
                result[key] = _parse_value_token(token, line=line_no, column=value_column, key=key)
                pos += 1
                continue

            if indent >= 4:
                raise FrontmatterError("nested maps deeper than two levels are not supported", line=line_no, column=indent + 1, key=key)
            if pos + 1 >= count:
                raise FrontmatterError("block header has no indented child block", line=line_no, column=indent + 1, key=key)
            next_line_no, next_raw = self.entries[pos + 1]
            next_indent = _leading_spaces(next_raw)
            if next_indent != indent + 2:
                raise FrontmatterError(
                    f"child block must be indented by exactly 2 spaces (got {next_indent})",
                    line=next_line_no,
                    column=1,
                    key=key,
                )
            child_content = next_raw[next_indent:]
            if child_content.startswith("- "):
                items: list[str] = []
                cursor = pos + 1
                while cursor < count:
                    item_line_no, item_raw = self.entries[cursor]
                    item_indent = _leading_spaces(item_raw)
                    if item_indent < indent + 2:
                        break
                    if item_indent != indent + 2:
                        raise FrontmatterError("unexpected indentation inside block list", line=item_line_no, column=1, key=key)
                    item_text = item_raw[indent + 2:]
                    if not item_text.startswith("- "):
                        raise FrontmatterError("cannot mix mapping keys and list items in one block", line=item_line_no, column=item_indent + 1, key=key)
                    item_token = item_text[2:]
                    if not item_token.startswith('"'):
                        raise FrontmatterError('block list items must be double-quoted strings ("...")', line=item_line_no, column=item_indent + 3, key=key)
                    parsed_item = _parse_value_token(
                        item_token,
                        line=item_line_no,
                        column=item_indent + 3,
                        key=key,
                    )
                    items.append(parsed_item)
                    cursor += 1
                result[key] = items
                pos = cursor
            else:
                if child_content.startswith("-"):
                    raise FrontmatterError("list item marker must be '- ' followed by a quoted string", line=next_line_no, column=next_indent + 1, key=key)
                child, cursor = self.parse_mapping(indent + 2, pos + 1)
                result[key] = child
                pos = cursor
        return result, pos


def parse_frontmatter(text: str) -> FrontmatterResult:
    """Parse markdown text with strict frontmatter and return data plus body."""

    if not isinstance(text, str):
        raise FrontmatterError("input must be a text string", line=1, column=1)
    if text.startswith("\ufeff"):
        raise FrontmatterError("UTF-8 BOM is forbidden before opening delimiter", line=1, column=1)
    if "\r" in text:
        line = text.count("\n", 0, text.index("\r")) + 1
        raise FrontmatterError("CR carriage returns are forbidden; use LF line endings", line=line, column=1)
    if "\t" in text:
        line = text.count("\n", 0, text.index("\t")) + 1
        col = len(text[: text.index("\t")].rsplit("\n", 1)[-1]) + 1
        raise FrontmatterError("Tab characters are forbidden in frontmatter files", line=line, column=col)

    lines = text.split("\n")
    if not lines or lines[0] != "---":
        raise FrontmatterError("line 1 must be exactly '---'", line=1, column=1)
    end_idx: int | None = None
    for index in range(1, len(lines)):
        if lines[index] == "---":
            end_idx = index
            break
    if end_idx is None:
        raise FrontmatterError("closing '---' delimiter not found", line=1, column=1)

    entries: list[tuple[int, str]] = []
    for idx in range(1, end_idx):
        raw = lines[idx]
        line_no = idx + 1
        if raw.strip(" ") == "":
            raise FrontmatterError("blank lines are not allowed inside frontmatter", line=line_no, column=1)
        if raw.endswith(" "):
            raise FrontmatterError("trailing spaces are not allowed in frontmatter lines", line=line_no, column=len(raw))
        entries.append((line_no, raw))

    data, pos = _Parser(entries).parse_mapping(0, 0)
    if pos != len(entries):
        line_no, raw = entries[pos]
        raise FrontmatterError("unexpected indentation at top level", line=line_no, column=_leading_spaces(raw) + 1)

    body = "\n".join(lines[end_idx + 1 :])
    return FrontmatterResult(data=data, body=body, end_line=end_idx + 1)

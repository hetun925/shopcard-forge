"""Zero-dependency JSON Schema (Draft 2020-12 subset) validation."""

from __future__ import annotations

import copy
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.contracts.errors import ErrorCode, ForgeError
from src.contracts.io import canonical_json_text
from src.contracts.schema_defs import SCHEMA_DEFINITIONS
from src.contracts.serialization import to_plain

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
SCHEMA_FILES: tuple[str, ...] = tuple(sorted(SCHEMA_DEFINITIONS.keys()))
_MAX_ERRORS = 100
_MAX_DEPTH = 100


def schema_name_for_class(cls: type) -> str | None:
    from src.contracts.schema_defs import SCHEMA_FILE_BY_CLASS

    return SCHEMA_FILE_BY_CLASS.get(cls)


def _read_schema_from_disk(name: str) -> dict[str, Any]:
    path = SCHEMA_DIR / name
    if not path.is_file():
        raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, f"Schema file not found: {name}")
    import json

    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=32)
def _cached_schema(name: str) -> dict[str, Any]:
    return _read_schema_from_disk(name)


def load_schema(name: str) -> dict[str, Any]:
    if name not in SCHEMA_FILES:
        raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, f"Unknown contract schema: {name}")
    return copy.deepcopy(_cached_schema(name))


def _resolve_pointer(document: Any, pointer: str) -> Any:
    if pointer in ("", "#"):
        return document
    clean = pointer.lstrip("/")
    current = document
    for raw_token in clean.split("/") if clean else []:
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict) and token in current:
            current = current[token]
        else:
            raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, f"Unresolvable schema $ref pointer: {pointer}")
    return current


def _resolve_ref(ref: str, root_schema: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    if ref.startswith("#"):
        return _resolve_pointer(root_schema, ref[1:]), root_schema
    filename, _, fragment = ref.partition("#")
    if filename not in SCHEMA_FILES:
        raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, f"External $ref not in contract schema registry: {filename}")
    external_root = _cached_schema(filename)
    target = _resolve_pointer(external_root, fragment) if fragment else external_root
    return target, external_root


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if expected == "string":
        return isinstance(value, str)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, (list, tuple))
    return False


def _json_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    if type(left) is not type(right) and not (isinstance(left, (int, float)) and isinstance(right, (int, float))):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_json_equal(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(_json_equal(a, b) for a, b in zip(left, right))
    return left == right


def _validate(
    instance: Any,
    schema: dict[str, Any],
    root_schema: dict[str, Any],
    path: str,
    errors: list[dict[str, str]],
    depth: int,
) -> None:
    if len(errors) >= _MAX_ERRORS or depth > _MAX_DEPTH:
        return
    if not isinstance(schema, dict):
        return

    def add(keyword: str, detail: str) -> None:
        if len(errors) < _MAX_ERRORS:
            errors.append({"path": path, "keyword": keyword, "detail": detail})

    if "$ref" in schema:
        target, target_root = _resolve_ref(schema["$ref"], root_schema)
        _validate(instance, target, target_root, path, errors, depth + 1)

    if "type" in schema:
        expected = schema["type"]
        expected_list = expected if isinstance(expected, list) else [expected]
        if not any(_type_matches(instance, item) for item in expected_list):
            add("type", f"expected {expected_list}")
            return

    if "const" in schema and not _json_equal(instance, schema["const"]):
        add("const", "value differs from schema const")
    if "enum" in schema and not any(_json_equal(instance, item) for item in schema["enum"]):
        add("enum", "value is not in enum")

    if "anyOf" in schema:
        matched = False
        for branch in schema["anyOf"]:
            branch_errors: list[dict[str, str]] = []
            _validate(instance, branch, root_schema, path, branch_errors, depth + 1)
            if not branch_errors:
                matched = True
                break
        if not matched:
            add("anyOf", "value did not match any allowed schema branch")

    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                add("required", f"missing required property '{req}'")
        props = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key in sorted(instance.keys()):
            if key in props:
                _validate(instance[key], props[key], root_schema, f"{path}.{key}", errors, depth + 1)
            elif additional is False:
                add("additionalProperties", f"unexpected property '{key}'")
            elif isinstance(additional, dict):
                _validate(instance[key], additional, root_schema, f"{path}.{key}", errors, depth + 1)

    if isinstance(instance, (list, tuple)):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            add("minItems", f"expected at least {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            add("maxItems", f"expected at most {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            serialized = [canonical_json_text(item) for item in instance]
            if len(set(serialized)) != len(serialized):
                add("uniqueItems", "array items must be unique")
        if "items" in schema:
            for index, item in enumerate(instance):
                _validate(item, schema["items"], root_schema, f"{path}[{index}]", errors, depth + 1)

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            add("minLength", f"expected minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            add("maxLength", f"expected maxLength {schema['maxLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            add("pattern", "string does not match required pattern")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            add("minimum", f"must be >= {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            add("maximum", f"must be <= {schema['maximum']}")
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            add("exclusiveMinimum", f"must be > {schema['exclusiveMinimum']}")
        if "exclusiveMaximum" in schema and instance >= schema["exclusiveMaximum"]:
            add("exclusiveMaximum", f"must be < {schema['exclusiveMaximum']}")


def validate_payload(data: Any, schema_name: str) -> None:
    """Validate plain JSON data (or a dataclass/Enum-containing mapping) against a named schema."""
    if schema_name not in SCHEMA_FILES:
        raise ForgeError(ErrorCode.SCHEMA_VALIDATION_FAILED, f"Unknown schema name: {schema_name}")
    instance = to_plain(data)
    schema = _cached_schema(schema_name)
    errors: list[dict[str, str]] = []
    _validate(instance, schema, schema, "$", errors, 0)
    if errors:
        raise ForgeError(
            ErrorCode.SCHEMA_VALIDATION_FAILED,
            f"Schema validation failed for {schema_name}: {errors[0]['path']} [{errors[0]['keyword']}] {errors[0]['detail']}",
            details={"schema": schema_name, "issues": errors[:20]},
        )


def validate_dataclass_instance(obj: Any) -> None:
    name = schema_name_for_class(type(obj))
    if name is None:
        raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"No standalone schema for {type(obj).__name__}")
    validate_payload(obj.to_dict(), name)

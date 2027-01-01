"""Dataclass <-> plain JSON value conversion without third-party dependencies."""

from __future__ import annotations

import dataclasses
import math
import types
from collections.abc import Mapping
from dataclasses import MISSING
from enum import Enum
from pathlib import Path
from typing import Any, Union, get_args, get_origin, get_type_hints

from src.contracts.errors import ErrorCode, ForgeError

_NON_SERIALIZABLE_SKIP = "transient"


def to_plain(value: Any) -> Any:
    # Check Enum before str/int because all contract enums subclass str.
    if isinstance(value, Enum):
        return to_plain(value.value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Non-finite float is not valid canonical JSON")
        return value
    if isinstance(value, Path):
        return value.as_posix()
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclass_to_dict(value)
    if isinstance(value, Mapping):
        return {str(key): to_plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(item) for item in value]
    raise TypeError(f"Unsupported value for canonical serialization: {type(value).__name__}")


def dataclass_to_dict(obj: Any) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for field_info in dataclasses.fields(obj):
        if field_info.metadata.get(_NON_SERIALIZABLE_SKIP, False):
            continue
        result[field_info.name] = to_plain(getattr(obj, field_info.name))
    return result


def convert_value(target_type: Any, value: Any) -> Any:
    if target_type is Any:
        return value
    origin = get_origin(target_type)
    if origin in (Union, types.UnionType):
        args = get_args(target_type)
        if value is None and type(None) in args:
            return None
        last_error: Exception | None = None
        for option in args:
            if option is type(None):
                continue
            try:
                return convert_value(option, value)
            except (ValueError, TypeError, KeyError, ForgeError) as exc:
                last_error = exc
        raise ValueError(f"Value did not match any union option: {last_error}")
    if origin is tuple:
        if not isinstance(value, (list, tuple)):
            raise ValueError("Expected array value for tuple field")
        args = get_args(target_type)
        if not args:
            return tuple(value)
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(convert_value(args[0], item) for item in value)
        if len(args) != len(value):
            raise ValueError("Fixed tuple length mismatch")
        return tuple(convert_value(arg, item) for arg, item in zip(args, value))
    if origin is list:
        if not isinstance(value, (list, tuple)):
            raise ValueError("Expected array value for list field")
        args = get_args(target_type)
        return [convert_value(args[0], item) for item in value] if args else list(value)
    if origin is not None and (origin is dict or isinstance(origin, type) and issubclass(origin, Mapping)):
        return dict(value)
    if not isinstance(target_type, type):
        return value
    if issubclass(target_type, Enum):
        return value if isinstance(value, target_type) else target_type(value)
    if target_type is bool:
        if not isinstance(value, bool):
            raise ValueError("Expected boolean")
        return value
    if target_type is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Expected integer")
        return value
    if target_type is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Expected number")
        result = float(value)
        if not math.isfinite(result):
            raise ValueError("Expected finite number")
        return result
    if target_type is str:
        if not isinstance(value, str):
            raise ValueError("Expected string")
        return value
    if target_type is Path:
        if isinstance(value, Path):
            return value
        if not isinstance(value, str):
            raise ValueError("Expected path string")
        return Path(value)
    if dataclasses.is_dataclass(target_type):
        if isinstance(value, target_type):
            return value
        return dataclass_from_dict(target_type, value)
    return value


def coerce_fields(obj: Any) -> None:
    """Normalize list->tuple, str->Enum, dict->nested dataclass in __post_init__."""
    hints = get_type_hints(type(obj))
    for field_info in dataclasses.fields(obj):
        name = field_info.name
        target_type = hints.get(name, Any)
        raw = getattr(obj, name)
        try:
            converted = convert_value(target_type, raw)
        except ForgeError:
            raise
        except (ValueError, TypeError, KeyError) as exc:
            raise ForgeError(
                ErrorCode.SCHEMA_VALIDATION_FAILED,
                f"Invalid value for field '{name}': {exc}",
                details={"field": name},
            ) from exc
        object.__setattr__(obj, name, converted)


def dataclass_from_dict(cls: type, data: Mapping[str, Any]) -> Any:
    if not isinstance(data, Mapping):
        raise ForgeError(
            ErrorCode.SCHEMA_VALIDATION_FAILED,
            f"Expected object for {cls.__name__}, got {type(data).__name__}",
            details={"dataclass": cls.__name__},
        )
    field_map = {f.name: f for f in dataclasses.fields(cls)}
    transient_names = {f.name for f in dataclasses.fields(cls) if f.metadata.get(_NON_SERIALIZABLE_SKIP, False)}
    unknown = sorted(key for key in data.keys() if key not in field_map and key not in transient_names)
    if unknown:
        raise ForgeError(
            ErrorCode.SCHEMA_VALIDATION_FAILED,
            f"Unknown field(s) for {cls.__name__}: {', '.join(unknown[:5])}",
            details={"dataclass": cls.__name__, "unknown_fields": unknown},
        )
    hints = get_type_hints(cls)
    kwargs: dict[str, Any] = {}
    for name, field_info in field_map.items():
        if name in transient_names:
            # Transient runtime paths (font_path, asset_root) are never hydrated from JSON.
            continue
        if name in data:
            kwargs[name] = convert_value(hints[name], data[name])
        elif field_info.default is not MISSING or field_info.default_factory is not MISSING:
            continue
        else:
            raise ForgeError(
                ErrorCode.SCHEMA_VALIDATION_FAILED,
                f"Missing required field '{name}' for {cls.__name__}",
                details={"dataclass": cls.__name__, "field": name},
            )
    try:
        return cls(**kwargs)
    except ForgeError:
        raise
    except (ValueError, TypeError, KeyError) as exc:
        raise ForgeError(
            ErrorCode.SCHEMA_VALIDATION_FAILED,
            f"Could not construct {cls.__name__}: {exc}",
            details={"dataclass": cls.__name__},
        ) from exc


class ContractSerializable:
    """Mixin providing to_dict/from_dict for frozen dataclass contracts."""

    __slots__ = ()

    def to_dict(self) -> dict[str, Any]:
        return dataclass_to_dict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, validate: bool = True) -> Any:
        if validate:
            from src.contracts.schemas import schema_name_for_class, validate_payload

            schema_name = schema_name_for_class(cls)
            if schema_name is not None:
                validate_payload(data, schema_name)
        return dataclass_from_dict(cls, data)

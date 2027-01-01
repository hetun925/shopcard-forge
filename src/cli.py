"""Frozen CLI parser and dispatcher (owned by main; built from contracts.cli_spec.CLI_SPEC)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Sequence

from src import pipeline
from src.contracts.cli_spec import CLI_SPEC, PROGRAM_NAME, PROGRAM_VERSION
from src.contracts.errors import (
    EXIT_COMPLIANCE_GATE,
    EXIT_INTERNAL_ERROR,
    EXIT_INVALID_ARGUMENT,
    EXIT_OK,
    ErrorCode,
    ForgeError,
)
from src.contracts.io import canonical_json_text


class _ForgeArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> None:
        raise ForgeError(
            ErrorCode.INVALID_ARGUMENT,
            f"Invalid command line: {message}",
            hint=f"Run '{PROGRAM_NAME} --help' or '{PROGRAM_NAME} <command> --help' for valid options.",
        )


def build_parser() -> argparse.ArgumentParser:
    parser = _ForgeArgumentParser(prog=CLI_SPEC["prog"], description=CLI_SPEC["description"])
    parser.add_argument("--version", action="version", version=f"{PROGRAM_NAME} {PROGRAM_VERSION}")
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
        parser_class=_ForgeArgumentParser,
    )
    type_map = {"str": str, "int": int, "float": float, "path": Path}
    for sub_spec in CLI_SPEC["subcommands"]:
        sub = subparsers.add_parser(sub_spec["name"], help=sub_spec["help"], description=sub_spec["help"])
        groups = {}
        for group_spec in sub_spec["mutex_groups"]:
            groups[group_spec["name"]] = sub.add_mutually_exclusive_group(required=group_spec["required"])
        for arg in sub_spec["arguments"]:
            container = groups[arg["mutex_group"]] if arg["mutex_group"] else sub
            kwargs = {
                "dest": arg["dest"],
                "help": arg["help"],
                "default": arg["default"],
            }
            if arg["type"] == "bool":
                kwargs["action"] = "store_true"
            else:
                kwargs["type"] = type_map[arg["type"]]
                kwargs["required"] = arg["required"]
                if arg["choices"] is not None:
                    kwargs["choices"] = arg["choices"]
                if arg["metavar"] is not None:
                    kwargs["metavar"] = arg["metavar"]
            container.add_argument(arg["flag"], **kwargs)
    return parser


def _emit_error(err: ForgeError) -> None:
    envelope = json.dumps(err.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    sys.stderr.write(envelope + "\n")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        ns = parser.parse_args(list(argv) if argv is not None else None)
    except ForgeError as err:
        _emit_error(err)
        return err.exit_code
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code
        return 0 if exc.code is None else EXIT_INVALID_ARGUMENT

    handlers = {
        "demo": "run_demo",
        "render": "run_render",
        "check": "run_check",
        "preview": "run_preview",
    }
    try:
        handler_name = handlers.get(ns.command)
        if handler_name is None:
            raise ForgeError(ErrorCode.INVALID_ARGUMENT, f"Unknown subcommand: {ns.command}")
        summary = getattr(pipeline, handler_name)(ns)
        if "_raw_output" in summary:
            sys.stdout.write(summary["_raw_output"])
        else:
            sys.stdout.write(canonical_json_text(summary))
        return EXIT_OK if summary.get("gate_passed", True) else EXIT_COMPLIANCE_GATE
    except ForgeError as err:
        _emit_error(err)
        return err.exit_code
    except Exception as exc:
        if os.environ.get("SHOPCARD_FORGE_DEBUG") == "1":
            traceback.print_exc(file=sys.stderr)
        wrapped = ForgeError(
            ErrorCode.INTERNAL_ERROR,
            f"Unexpected internal error ({type(exc).__name__})",
            details={"exception_type": type(exc).__name__},
            hint="Set SHOPCARD_FORGE_DEBUG=1 for a local diagnostic traceback.",
        )
        _emit_error(wrapped)
        return EXIT_INTERNAL_ERROR


if __name__ == "__main__":
    raise SystemExit(main())

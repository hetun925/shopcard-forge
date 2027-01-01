"""CLI runner for `python -m tools.package_validator`."""

from __future__ import annotations

import json
import sys

from src.contracts.errors import ForgeError, exit_code_for


def run() -> int:
    from tools.package_validator import api

    try:
        return int(api.main(sys.argv[1:]))
    except ForgeError as err:
        line = json.dumps(err.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        sys.stderr.write(line + "\n")
        return err.exit_code
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code
        return exit_code_for("INVALID_ARGUMENT") if exc.code else 0


if __name__ == "__main__":
    raise SystemExit(run())

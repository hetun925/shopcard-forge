"""Cross-platform bootstrap for shopcard-forge CLI without installation."""

from __future__ import annotations

from pathlib import Path
import sys


def main() -> int:
    here = Path(__file__).resolve()
    for candidate in (here.parents[1], here.parents[3]):
        if (candidate / "src" / "cli.py").is_file():
            sys.path.insert(0, str(candidate))
            from src.cli import main as cli_main

            return cli_main(sys.argv[1:])
    sys.stderr.write(
        "shopcard-forge runtime src/cli.py not found relative to skill script; "
        "use an assembled skill package containing src/ or run inside a repository checkout\n"
    )
    return 3


if __name__ == "__main__":
    raise SystemExit(main())

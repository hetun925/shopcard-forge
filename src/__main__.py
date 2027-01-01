"""Allow `python -m src` as an alias of `python -m src.cli`."""

from src.cli import main

if __name__ == "__main__":
    raise SystemExit(main())

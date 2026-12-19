"""Check an ADR dependency at a stage handoff."""
import argparse
from pathlib import Path

from . import DecisionError, require_accepted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--library", required=True)
    parser.add_argument("adr")
    args = parser.parse_args()
    try:
        require_accepted(args.directory, args.adr, library=args.library)
    except DecisionError as exc:
        parser.exit(1, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

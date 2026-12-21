"""Plan repository checks and declared package suites exactly once."""
import argparse
import sys
from pathlib import Path

from discovery import discover


def _select_packages(packages, mode, names, repository):
    reserved = set(repository) | {"integration", "evaluation-routing"}
    aliases = {}
    for key, suite in packages.items():
        if any(c.isspace() for c in key):
            raise ValueError(f"invalid identity {key!r}")
        aliases.setdefault(suite["id"], []).append(key)

    if mode in ("quick", "full"):
        for key, suite in packages.items():
            tags = suite.get("tags", [])
            if "explicit" in tags:
                continue
            inferred = "suites.yaml[" not in suite["source"]
            if mode == "full" or ("quick" in tags and not inferred):
                names.append(key)

    seen = set()
    for name in names:
        key = name
        if name not in reserved and name in aliases:
            matches = aliases[name]
            if len(matches) != 1:
                raise ValueError(f"{name}: candidates {matches}")
            key = matches[0]
        if ":" in key and key not in packages:
            raise ValueError(f"unknown suite {key}")
        if key in seen:
            continue
        seen.add(key)
        label = name
        if mode != "suite" and key in packages:
            short = packages[key]["id"]
            if len(aliases[short]) == 1 and short not in reserved:
                label = short
        yield label, key


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode")
    parser.add_argument("names")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("repository", nargs="*")
    parser.add_argument("--root", type=Path)
    args = parser.parse_args()
    root = (args.root or Path(__file__).resolve().parents[3]).resolve()
    try:
        packages = discover(root, args.strict)
        for label, identity in _select_packages(packages, args.mode, args.names.split(), args.repository):
            print(label, identity)
    except ValueError as error:
        sys.exit(str(error))

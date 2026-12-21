"""Plan repository checks and declared package suites exactly once."""
import sys
from pathlib import Path

from discovery import discover


def select(root, mode, names, repository):
    packages = discover(root)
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
    root = Path(__file__).resolve().parents[3]
    try:
        for label, identity in select(root, sys.argv[1], sys.argv[2].split(), sys.argv[3:]):
            print(label, identity)
    except ValueError as error:
        sys.exit(str(error))

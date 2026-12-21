"""Resolve aggregate selections against the registry and package declarations."""
import sys
from pathlib import Path

from discovery import discover


def select(root, mode, names, entries):
    registry = {}
    targets = {}
    for entry in entries:
        name, runner, profile = entry.split("|")
        registry[name] = profile
        kind, _, path = runner.partition(":")
        target = root / (path or runner)
        if kind == "unittest":
            target /= "tests"
        elif kind == "cases":
            target /= "tests/cases"
        targets[target.resolve()] = name

    packages = discover(root)
    aliases = {}
    selected = dict.fromkeys(names)
    for key, suite in packages.items():
        if any(c.isspace() for c in key):
            raise ValueError(f"invalid identity {key!r}")
        alias = targets.get(Path(suite["path"]))
        declared = "suites.yaml[" in suite["source"]
        if alias and (declared or mode == "suite"):
            aliases[alias] = key
        if mode == "affected" and registry.get(alias) == "explicit":
            selected.pop(key, None)
        if mode not in ("quick", "full") or not declared:
            continue
        tags = suite.get("tags", [])
        if alias:
            selected.pop(alias, None)
        if "explicit" in tags or registry.get(alias) == "explicit":
            continue
        if mode == "full" or "quick" in tags or registry.get(alias) == "quick":
            selected[key] = None

    emitted = set()
    for name in selected:
        key = aliases.get(name, name)
        if key not in packages and name not in registry and ":" not in name:
            matches = [k for k, s in packages.items() if s["id"] == name]
            if len(matches) > 1:
                raise ValueError(f"{name}: candidates {matches}")
            if matches:
                key = matches[0]
        if ":" in key and key not in packages:
            raise ValueError(f"unknown suite {key}")
        if mode == "affected":
            if key in emitted or registry.get(name) == "explicit":
                continue
            if "explicit" in packages.get(key, {}).get("tags", []):
                continue
            emitted.add(key)
        yield name, key


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3]
    try:
        for label, identity in select(root, sys.argv[1], sys.argv[2].split(), sys.argv[3:]):
            print(label, identity)
    except ValueError as error:
        sys.exit(str(error))

"""Discover exported commands.json registrations without importing providers."""
from collections import Counter, defaultdict
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import sys

import yaml


class Diagnostic(ValueError):
    def __init__(self, code, reason):
        self.code = code
        super().__init__(f"{code}: {reason}")


def _public(owner, exports, key):
    value = exports.get(key)
    if not isinstance(value, str) or not value:
        raise Diagnostic(65, "CAPABILITY_UNAVAILABLE: entry_not_declared")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or "src" in path.parts:
        raise Diagnostic(67, "ENTRY_ESCAPE")
    resolved = (owner / path).resolve(strict=True)
    if not resolved.is_relative_to(owner) or resolved != owner / path or not resolved.is_file():
        raise Diagnostic(67, "ENTRY_ESCAPE")
    return resolved


def _providers(root, errors):
    for tree, kind in (("modules", "module"), ("skills", "skill")):
        base = root / tree
        if base.is_symlink():
            continue
        for directory, children, files in os.walk(base):
            children.sort()
            if "manifest.yaml" not in files:
                continue
            children.clear()
            owner = Path(directory)
            path = owner / "manifest.yaml"
            try:
                if path.is_symlink():
                    raise Diagnostic(67, "MANIFEST_ESCAPE")
                data = yaml.safe_load(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or "commands" not in (data.get("exports") or {}):
                    continue
                if (data.get("kind") != kind or data.get("schema_version") != 1
                        or not isinstance(data.get("exports"), dict)
                        or not isinstance(data.get("name"), str) or not data["name"]
                        or not isinstance(data.get("version"), str) or not data["version"]):
                    raise Diagnostic(65, "CAPABILITY_UNAVAILABLE: contract_incompatible")
                yield owner, (kind, data["name"]), data["version"], data["exports"]
            except (OSError, ValueError, TypeError, yaml.YAMLError) as exc:
                errors.append(str(exc))


def _catalog(root):
    errors = []
    providers = list(_providers(Path(root).resolve(strict=True), errors))
    counts = Counter(item[1] for item in providers)
    routes = defaultdict(list)
    for owner, identity, version, exports in providers:
        label = f"{identity[0]}:{identity[1]}@{version}"
        try:
            metadata = _public(owner, exports, "commands")
            data = json.loads(metadata.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("contract_version") != "1.0":
                raise Diagnostic(65, "CAPABILITY_UNAVAILABLE: contract_incompatible")
            pending = []
            if not isinstance(data.get("commands"), list):
                raise Diagnostic(67, "invalid command list")
            for item in data["commands"]:
                aliases = item.get("aliases", [])
                if not isinstance(aliases, list):
                    raise Diagnostic(67, "invalid aliases")
                for name in [item["name"], *aliases]:
                    if not isinstance(name, str) or not re.fullmatch(r"[\w-]+(?: [\w-]+)*", name):
                        raise Diagnostic(67, "invalid command")
                    problem = None
                    if counts[identity] > 1:
                        problem = Diagnostic(66, "PACKAGE_IDENTITY_CONFLICT: " + label)
                    elif item.get("capabilities_required"):
                        problem = Diagnostic(65, "CAPABILITY_UNAVAILABLE: required_capability_missing")
                    elif not isinstance(item.get("entry"), str) or item["entry"] not in exports:
                        problem = Diagnostic(65, "CAPABILITY_UNAVAILABLE: entry_not_declared")
                    pending.append((name, (label, owner, exports, item, problem)))
            for name, entry in pending:
                routes[name].append(entry)
        except (OSError, RuntimeError, KeyError, AttributeError, TypeError, ValueError) as exc:
            errors.append(f"{label}: {exc}")
    result = {}
    for name, entries in sorted(routes.items()):
        if len(entries) > 1:
            labels = sorted(entry[0] for entry in entries)
            result[name] = Diagnostic(66, f"REGISTRATION_CONFLICT: {labels}")
        else:
            result[name] = entries[0][-1] or entries[0]
    return result, sorted(errors)


def help_text(root):
    routes, errors = _catalog(root)
    lines = ["Available commands"]
    for name, entry in routes.items():
        description = str(entry) if isinstance(entry, Diagnostic) else (
            entry[0] + " " + str(entry[3].get("summary", "")))
        lines.append(f"{name}  {description}".rstrip())
    return "\n".join(lines + errors)


def run(root, args):
    routes, errors = _catalog(root)
    for length in range(len(args), 0, -1):
        name = " ".join(args[:length])
        if name not in routes or name.split() != args[:length]:
            continue
        route = routes[name]
        if isinstance(route, Diagnostic):
            raise route
        label, owner, exports, command, _ = route
        try:
            path = _public(owner, exports, command["entry"])
            if path.suffix != ".py":
                raise Diagnostic(67, "invalid entry format")
            spec = spec_from_file_location("command_provider", path)
            module = module_from_spec(spec)
            spec.loader.exec_module(module)
            return module.main(args[length:])
        except Exception as exc:
            raise Diagnostic(67, f"EXECUTION_INFRASTRUCTURE: {label}: {exc}") from exc
    raise Diagnostic(65, f"CAPABILITY_UNAVAILABLE: command_not_declared {errors}")


def main(root, args):
    try:
        if not args or args[0] in ("help", "--help"):
            if len(args) > 1:
                routes, errors = _catalog(root)
                name = " ".join(args[1:])
                if name not in routes:
                    raise Diagnostic(65, f"CAPABILITY_UNAVAILABLE: command_not_declared {errors}")
                if isinstance(routes[name], Diagnostic):
                    raise routes[name]
                print(name, routes[name][0], routes[name][3].get("summary", ""))
                return 0
            print(help_text(root))
            return 0
        if args[0].startswith("-"):
            raise Diagnostic(64, "CLI_USAGE")
        return run(root, args)
    except Diagnostic as exc:
        print(exc, file=sys.stderr)
        return exc.code
    except OSError:
        return 67


if __name__ == "__main__":
    sys.exit(main(Path(__file__).resolve().parents[5], sys.argv[1:]))

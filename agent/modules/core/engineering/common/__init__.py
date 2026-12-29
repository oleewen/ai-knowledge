"""Read-only engineering profile checks and installer package selection."""
from graphlib import TopologicalSorter
from pathlib import Path
import re

import yaml


def select_profile(package_root, technical_version):
    """Return a versioned configuration template for the requested technical version."""
    path = Path(package_root)
    manifest = yaml.safe_load((path / "manifest.yaml").read_text())
    rules = yaml.safe_load((path / "rules.yaml").read_text())
    # Engineering rules retain their own four-part date, independent of package schema.
    stamp = re.fullmatch(r"([0-9]{4})\.([0-9]{2})\.([0-9]{2})\.([1-9][0-9]*)",
                         str(rules.get("rule_version")))
    if (type(manifest.get("schema")) is not int or manifest["schema"] != 2
            or rules.get("schema_version") != 1 or rules.get("contract_version") != "1.0"
            or not stamp or stamp.expand(r"\1.\2\3.\4") != manifest.get("version")):
        raise ValueError("engineering_rules_incompatible")
    if technical_version not in rules["profiles"]:
        raise ValueError(f"engineering_version_unsupported: {technical_version}")
    return dict(rules["profiles"][technical_version])


def check_approval(profile):
    """Reject approval bypass keys even in nested profile layers."""
    if isinstance(profile, dict):
        if "skip_approval" in profile:
            raise ValueError("engineering_approval_bypass")
        for value in profile.values():
            check_approval(value)
    elif isinstance(profile, list):
        for value in profile:
            check_approval(value)


def installation_order(manifests, requested, capabilities=()):
    """Resolve the selected package closure for the existing package installer."""
    packages = {entry["name"]: entry for entry in manifests}
    if any(type(m.get("schema")) is not int or m["schema"] != 2 for m in packages.values()):
        raise ValueError("engineering_manifest_incompatible")
    enabled = set(capabilities)
    known = {(name, capability) for name, entry in packages.items()
             for capability in entry.get("capabilities", {})}
    if enabled - known:
        raise ValueError(f"engineering_capability_unsupported: {sorted(enabled - known)}")
    graph = {}
    pending = list(dict.fromkeys(requested))
    while pending:
        name = pending.pop()
        if name in graph:
            continue
        if name not in packages:
            raise ValueError(f"engineering_dependency_missing: {name}")
        entry = packages[name]
        dependencies = dict(entry["dependencies"])
        for capability, requirements in entry.get("capabilities", {}).items():
            if (name, capability) in enabled:
                dependencies.update(requirements)
        graph[name] = tuple(sorted(dependencies))
        pending.extend(graph[name])
    if any(name not in graph for name, _ in enabled):
        raise ValueError("engineering_capability_owner_not_selected")
    return tuple(TopologicalSorter(graph).static_order())

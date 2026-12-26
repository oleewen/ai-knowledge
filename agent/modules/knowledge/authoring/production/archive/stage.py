"""Read-only stage handoff. Outputs are proposals for the normal archive gates."""
import re

from modules.knowledge.instance import identity


def preview(links, references, *, verified=()):
    """Resolve stage FRs to features or hosted clauses. AC here means acceptance."""
    for source, targets in links.items():
        if not re.fullmatch(r"FR-[\w.-]+", source) or not targets or isinstance(targets, str):
            raise ValueError("expected FR with at least one target")
        for target in targets:
            if re.fullmatch(r"FT-[\w.-]+", target):
                continue
            host, _, clause = target.partition("#")
            parents, _, entity = host.rpartition("/")
            if not re.fullmatch(r"[\w.-]+", clause) or not re.fullmatch(r"[A-Z]+-[\w.-]+", entity):
                raise ValueError("expected FT or hosted clause")
            hierarchy = entity.split("-", 1)[0]
            if hierarchy in ("AC", "FR"):
                raise ValueError("stage identifiers cannot host clauses")
            identity.perspective_and_layer(hierarchy)
            if hierarchy in identity.scoped_hosts():
                identity.identity(entity, parents)
            elif "/" in host:
                raise ValueError(f"{hierarchy} does not accept a host chain")
    result = {"links": links, "reuse": [], "candidates": []}
    for ref in dict.fromkeys(references):
        if ref.startswith(("UC-", "BR-")):
            result["reuse" if ref in verified else "candidates"].append(ref)
    return result


def reconcile(existing, incoming):
    """Plan operation facts without mutating the source or publishing candidates."""
    plan = {"add": [], "candidates": [], "conflicts": []}
    keys = ("subject", "capability", "kind", "scope", "version", "effective")
    required = (*keys, "verified_at", "recorded_at", "evidence")
    groups = {}
    for fact in [*existing, *incoming]:
        if (not all(fact.get(k) for k in required)
                or fact.get("value") is None
                or fact["kind"] not in ("current", "requirement", "target")
                or not re.fullmatch(r"APP-[\w.-]+/MS-[\w.-]+/AS-[\w.-]+", fact["subject"])
                or not re.fullmatch(r"AC-[\w.-]+", fact.get("capability") or "")):
            if fact in incoming:
                plan["candidates"].append(fact)
            continue
        key = tuple(fact[k] for k in keys)
        groups.setdefault(key, []).append(fact)
    for group in groups.values():
        first = group[0]
        if any(row["value"] != first["value"]
               for row in group):
            plan["conflicts"].extend(group)
        elif first not in existing:
            plan["add"].append(first)
    if plan["conflicts"]:
        plan["add"].clear()
    return plan

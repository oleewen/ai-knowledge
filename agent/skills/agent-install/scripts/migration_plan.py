"""Read-only legacy inventory. All action paths are relative to store unless absolute."""
import argparse
import hashlib
import json
import os
import re
import stat
from itertools import product
from pathlib import Path

from migration_plan_history import HISTORY, PRESERVED

CATEGORIES = ("rules", "protocols", "layouts", "semantics", "scripts")


def snapshot(path):
    """Capture the leaf itself, including dangling links, never the link referent."""
    path = Path(path)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return {"kind": "missing"}
    mode = info.st_mode
    kind = ("link" if stat.S_ISLNK(mode) else "file" if stat.S_ISREG(mode)
            else "directory" if stat.S_ISDIR(mode) else "special")
    result = dict(kind=kind, mode=mode, mtime_ns=info.st_mtime_ns,
                  sha256=None, link_target=None)
    if kind == "link":
        result["link_target"] = os.readlink(path)
    elif kind == "file":
        result["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _leaves(root):
    if root.is_symlink() or not root.is_dir():
        if root.is_symlink() or root.exists():
            yield root
        return
    for child in sorted(root.iterdir()):
        yield from _leaves(child)


def _owner(source):
    # Same byte sequence and FNV-1a arithmetic as agent_install_owner_key.
    key = 2166136261
    for byte in os.fsencode(source):
        key = ((key ^ byte) * 16777619) & 0xffffffff
    return f"{key:08x}"


def _inspect(plan, root, rel):
    """Refuse symlinks in any parent below the caller's root."""
    path = root / rel
    for parent in (root, *[root / p for p in reversed(Path(rel).parents) if p != Path(".")]):
        if parent.is_symlink():
            plan["snapshots"][str(parent)] = snapshot(parent)
            return {"kind": "unsafe"}
    result = snapshot(path)
    plan["snapshots"][str(path)] = result
    return result


def _claims(plan, store, category):
    rel = Path(".agent-install/manifests") / category
    info = _inspect(plan, store, rel)
    if info["kind"] == "missing":
        return {}
    if info["kind"] != "directory":
        return None
    claims = {}
    for file in sorted((store / rel).glob("*.manifest")):
        if _inspect(plan, store, rel / file.name)["kind"] != "file":
            return None
        lines = file.read_text().splitlines()
        if not lines or lines[0] != "# agent-install manifest v1":
            return None
        for name in lines[1:]:
            claims.setdefault(name, set()).add(file.stem)
    return claims


def _materialized(plan, store, agent, old, claims):
    # 405fbd14 wrote foundation + generated wrappers outside the category
    # manifest. Require both parts of that layout AND same-source module claims.
    anchors = ("scripts/docs-core.sh", "scripts/tools/validate-knowledge.sh")
    modules = _claims(plan, store, "modules")
    if not modules:
        return False
    for item in (*anchors, old):
        if claims.get(item.split("/")[1]):
            return False
        target, digest, *_ = HISTORY[item]
        if modules.get(target.split("/")[1]) != {_owner(agent / "modules")}:
            return False
        if _inspect(plan, store, item).get("sha256") != digest:
            return False
    return True


def _reason(plan, store, agent, old, info, claims):
    if info["kind"] != "file":
        return "unsafe-type"
    if old not in HISTORY and old not in PRESERVED:
        return "unmapped"
    category, entry, *_ = old.split("/")
    if claims is None:
        return "unsafe-manifest"
    owners = claims.get(entry, set())
    if len(owners) > 1:
        return "ownership-conflict"
    if not owners and category == "scripts" and _materialized(plan, store, agent, old, claims):
        plan["evidence"][old] = "materialized-405fbd14"
    elif owners == {_owner(agent / category)}:
        plan["evidence"][old] = "source-manifest"
    else:
        return "unmanaged"
    if old in PRESERVED:
        return "historical-original" if info["sha256"] == PRESERVED[old] else "modified"
    target, *accepted = HISTORY[old]
    if info["sha256"] not in accepted:
        return "modified"
    src = _inspect(plan, agent, target)
    dest = _inspect(plan, store, target)
    if target in plan["planned"]:
        dest = plan["snapshots"][plan["planned"][target]]
    if src["kind"] != "file" or dest["kind"] != "file" or dest["sha256"] != src["sha256"]:
        return "unreachable-target"
    return None


IDES = ("codex", "claude", "cursor", "trae", "workbuddy", "kiro")
_REFERENCE = re.compile(
    r"(?<![\w.-])(" + "|".join(CATEGORIES) + r")(?:/[\w./-]*)?(?![\w.-])"
)


def instruction_refs(text):
    for match in _REFERENCE.finditer(text):
        # Bare directory names in project tree listings are not store paths.
        if "/" in match.group().rstrip("/") or text.endswith("/", 0, match.start()):
            yield match


def rule_choices(text, match):
    """Only literal, single-component brace lists narrow a rules/ reference."""
    if match.group() != "rules/":
        return []
    choices = re.match(r"\{([\w-]+(?:,[\w-]+)+)\}/(?=$|[\s`'\"])", text[match.end():])
    return ["rules/" + name for name in choices[1].split(",")] if choices else []


def _consumer_ref(store, raw):
    """Return a legacy key, '' for an uncertain target, or None for unrelated paths."""
    parts = Path(raw).parts
    if ".." in parts:
        # Never cancel a symlink with '..' or inspect anything outside the store.
        current = store
        for part in parts:
            if part == "..":
                if current == store:
                    return ""
                current = current.parent
            else:
                current /= part
                if current.is_symlink():
                    return ""
    ref = os.path.normpath(raw)
    if ref.split("/", 1)[0] in CATEGORIES:
        return ref
    if parts and parts[0] in CATEGORIES:
        return "" if ref == "." else parts[0]
    return None


def _consumers(plan, home, store, target):
    """Inventory known IDE category links and instructions, including broken refs."""
    blocked = set()
    prefixes = (str(store), ".agents", "$AGENT_HOME", "${AGENT_HOME}")
    prefixes += tuple(f"{root}/.{ide}" for root, ide in product((home, "~"), IDES))
    rooted = re.compile(r"(?:" + "|".join(map(re.escape, prefixes)) + r")/([\w./-]+)")

    def record(ref, path, ide):
        if ide and ide not in plan["ides"]:
            plan["ides"].append(ide)
        group = plan["consumers"].setdefault(ref, [])
        if str(path) not in group:
            group.append(str(path))

    def link_consumer(path, ide=None):
        info = snapshot(path)
        plan["snapshots"][str(path)] = info
        target = Path(os.path.normpath(path.parent / info["link_target"]))
        if target.is_relative_to(store):
            ref = target.relative_to(store)
            record(str(ref) if ref.parts else "", path, ide)

    def references(path, ide=None, explicit=False):
        # Resolve relative references at the destination, using the bytes
        # expected there after this selection. Activation rescans actual files.
        source = plan["planned"].get(str(path.relative_to(store))) if explicit else None
        content = (Path(source) if source else path).read_text(errors="replace")
        if explicit:
            # Match the full tail so separators before the category also normalize.
            refs = [m[1].lstrip("/") for m in rooted.finditer(content)]
            for match in re.finditer(r"(?<![\w./-])\.{1,2}/[\w./-]+", content):
                target = path.parent / match.group()
                if Path(os.path.normpath(target)).is_relative_to(store):
                    refs.append(str(target.relative_to(store)))
        else:
            refs = []
            for match in instruction_refs(content):
                refs.extend(rule_choices(content, match) or [match.group()])

        aliases = set()
        canonical = set()
        for raw in refs:
            # A sentence period is punctuation, but a final '..' is a directory.
            name = raw if raw.split("/")[-1] in (".", "..") else raw.rstrip(".")
            ref = _consumer_ref(store, name)
            if ref is None:
                continue
            record(ref, path, ide)
            if explicit:
                plan["snapshots"][str(path)] = snapshot(path)
            elif ref == raw.rstrip("./"):
                canonical.add(ref)
            else:
                aliases.add(ref)

        # Instruction preview releases pairs by literal spelling. A rewrite of
        # one occurrence cannot discharge an unresolved alias in the same file.
        for old in canonical:
            if any(not ref or old == ref or old.startswith(ref + "/") for ref in aliases):
                blocked.add(old)

    for category in (*CATEGORIES, "skills", "modules"):
        for path in _leaves(store / category):
            if path.is_symlink():
                link_consumer(path)
            elif category in ("skills", "modules") and path.is_file():
                references(path, explicit=True)

    for rel in plan["planned"]:
        path = store / rel
        if plan["snapshots"][str(path)]["kind"] == "missing":
            references(path, explicit=True)

    bases = [home]
    if target is not None and Path(target).absolute() != home:
        bases.append(Path(target).absolute())
    for base, ide in product(bases, (*IDES, None)):
        root = base / ("." + ide) if ide else base
        if root.is_symlink():
            # An opaque IDE root cannot prove that references have been migrated.
            plan["snapshots"][str(root)] = snapshot(root)
            record("", root, ide)
            continue
        if not root.is_dir():
            continue
        if ide:
            for category in CATEGORIES:
                for path in _leaves(root / category):
                    if not path.is_symlink():
                        continue
                    link_consumer(path, ide)
        for name in ("AGENTS.md", "CLAUDE.md"):
            path = root / name
            info = _inspect(plan, root, name)
            if info["kind"] == "link":
                record("", path, ide)
            elif info["kind"] == "file":
                references(path, ide)
    return blocked


def _pending(plan, old, migrated):
    for ref, paths in list(plan["consumers"].items()):
        if not ref or old == ref or old.startswith(ref + "/"):
            group = plan["consumers"].setdefault(old, [])
            group.extend(p for p in paths if p not in group)
    return any(p not in migrated for p in plan["consumers"].get(old, ()))


def _preview_install(plan, store, agent, planned):
    for name, source in sorted(planned.items(), key=lambda item: str(item[0])):
        rel = Path(name)
        if (rel.is_absolute() or ".." in rel.parts or str(rel) != str(name)
                or len(rel.parts) < 2 or rel.parts[0] not in {"modules", "skills"}):
            raise ValueError(f"invalid install path: {name}")
        source = Path(source).absolute()
        if source != agent / rel:
            raise ValueError(f"unexpected install source: {source}")
        src = _inspect(plan, agent, rel)
        dest = _inspect(plan, store, rel)
        if src["kind"] != "file" or dest["kind"] not in ("missing", "file"):
            plan["keep"][str(rel)] = "unsafe-install"
            continue
        plan["planned"][str(rel)] = str(source)
        if dest["kind"] == "missing":
            plan["add"].append(str(rel))
        elif dest["sha256"] != src["sha256"]:
            plan["overwrite"].append(str(rel))
            plan["backup"].append(str(rel))


def build_plan(store, agent_root, *, home, target=None, planned=None, migrated=()):
    """Return JSON-ready actions. Roots must be trusted, absolute or cwd-relative.

    A distinct project target contributes consumers without authorizing edits.
    planned maps each selected modules/skills destination to its source under
    agent_root. Omit it to require already installed replacements. migrated
    lists absolute consumer paths verified by the caller for ALL their refs.
    Rebuild and compare the entire plan before cutover. No action is applied.
    """
    store, agent = Path(store).absolute(), Path(agent_root).absolute()
    if store.is_symlink():
        raise ValueError("symlink store")
    plan = dict(delete=[], keep={}, snapshots={}, migrate={}, ides=[], consumers={},
                evidence={}, replacements={}, planned={}, add=[], overwrite=[], backup=[])
    _preview_install(plan, store, agent, planned or {})
    _inspect(plan, store, "manifest.lock")
    migrated = {str(Path(p).absolute()) for p in migrated}
    blocked = _consumers(plan, Path(home).absolute(), store, target)
    for category in CATEGORIES:
        claims = _claims(plan, store, category)
        for path in _leaves(store / category):
            old = str(path.relative_to(store))
            info = _inspect(plan, store, old)
            reason = _reason(plan, store, agent, old, info, claims)
            if not reason and old not in blocked:
                plan["replacements"][old] = HISTORY[old][0]
            if _pending(plan, old, migrated) and not reason:
                reason = "pending-consumer"
            if reason:
                plan["keep"][old] = reason
            else:
                plan["migrate"][old] = HISTORY[old][0]
                plan["delete"].append(old)
                plan["backup"].append(old)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", required=True)
    parser.add_argument("--home", required=True)
    parser.add_argument("--store", required=True)
    parser.add_argument("--agent-root", required=True)
    parser.add_argument("--planned", type=json.loads, default={}, help="JSON destination -> source")
    args = parser.parse_args()
    if not isinstance(args.planned, dict):
        parser.error("--planned requires an object")
    try:
        plan = build_plan(args.store, args.agent_root, home=args.home, planned=args.planned)
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(plan, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()

"""Approval and transaction boundary for agent-install."""
import argparse
import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

from migration_cutover_journal import Journal, guard
import migration_archive as archive
import migration_ides as ides
import migration_instructions as instructions
import migration_plan as inventory


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("store", "home", "agent-root", "target"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--agents", required=True)
    parser.add_argument("--scope", required=True, choices=("a", "s", "m", "c"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--approve-migration")
    parser.add_argument("--plan-json", type=json.loads)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command[:1] != ["--"] or len(args.command) < 2:
        parser.error("expected -- COMMAND")
    for path in (args.store, args.home, args.agent_root, args.target):
        if not path.is_absolute() or ".." in path.parts:
            parser.error(f"invalid root: {path}")
    return args


EXCLUDED = {"README", "README.md", "readme.md", "tests", "evals", "__pycache__",
            ".pytest_cache", ".hypothesis", ".DS_Store", "test-core.sh", "grader.md"}


def default_files(args):
    if os.environ.get("AM_DEFAULT_PLAN") != "1" or args.scope not in ("a", "s"):
        return
    routing = args.agent_root / "skills/routing.md"
    if routing.is_file() and not routing.is_symlink():
        yield routing
    if args.scope == "a":
        for group in ("knowledge/instance", "knowledge/authoring", "core/collaboration", "core/development"):
            contracts = args.agent_root / "modules" / group / "contracts"
            for path in inventory._leaves(contracts):
                if path.is_file() and not path.is_symlink() and included(path.relative_to(args.agent_root)):
                    yield path


def selected_roots(args):
    if args.plan_json is not None:
        for package in args.plan_json["packages"]:
            rel = Path(package["store_path"])
            if (rel.is_absolute() or ".." in rel.parts or len(rel.parts) < 2
                    or rel.parts[0] not in ("skills", "modules")
                    or Path(package["source"]).resolve() != (args.agent_root / rel).resolve()):
                raise ValueError(f"invalid package: {rel}")
            yield args.agent_root / rel
        yield from default_files(args)
        return
    for category, scope in (("skills", "s"), ("modules", "m")):
        if args.scope not in ("a", scope):
            continue
        for root in sorted((args.agent_root / category).glob("*")):
            if ((root.name.startswith(".") and root.name not in EXCLUDED)
                    or root.name in ("agent-publish", "kb-publish")):
                continue
            yield root


def included(rel):
    parts = rel.parts[:-1] if rel.parts[-2:] == ("references", "README.md") else rel.parts
    return not any(p in EXCLUDED or p.endswith((".pyc", ".pyo")) for p in parts)


def distributed(root):
    if not included(Path(root.name)) and root.parts[-2:] != ("references", "README.md"):
        return
    if root.is_file():
        yield root
        return
    manifest = root / "manifest.yaml"
    include = None
    if manifest.is_file():
        import yaml
        data = yaml.safe_load(manifest.read_bytes()) or {}
        include = (data.get("distribution") or {}).get("include")
    for path in inventory._leaves(root):
        rel = path.relative_to(root) if path != root else Path(path.name)
        if include is not None and not any(rel.is_relative_to(str(p).lstrip("/")) for p in include):
            continue
        if included(rel):
            yield path


def install_arguments(command):
    args = iter(command[1:])
    for arg in args:
        if arg == "--approve-migration":
            next(args, None)
        elif arg != "--dry-run" and not arg.startswith("--approve-migration="):
            yield arg


def option_values(command, name):
    for i, arg in enumerate(command):
        if arg == name:
            yield command[i + 1]
        elif arg.startswith(name + "="):
            yield arg.partition("=")[2]


def external_roots(args, sources):
    for raw in sources:
        path = Path(raw).expanduser().resolve()
        if (path / "agent").is_dir():
            path /= "agent"
        if (path / "SKILL.md").is_file():
            if args.scope in ("s", "a"):
                yield Path("skills") / path.name, path
            continue
        for category, scope in (("skills", "s"), ("modules", "m")):
            if args.scope not in ("a", scope):
                continue
            base = path if path.name == category else path / category
            if category == "skills" and not base.is_dir():
                children = (p for p in path.glob("*") if (p / "SKILL.md").is_file())
            else:
                children = base.glob("*")
            for child in sorted(children):
                if not child.name.startswith(".") and child.name not in ("agent-publish", "kb-publish"):
                    yield Path(category) / child.name, child


def add_external(plan, store, external):
    # Journal arbitrary copies without granting them catalog provenance.
    for destination, root in external:
        for path in distributed(root):
            rel = destination / path.relative_to(root)
            name = str(rel)
            src = inventory.snapshot(path)
            dest = inventory._inspect(plan, store, rel)
            if src["kind"] != "file" or dest["kind"] not in ("missing", "file"):
                plan["keep"][name] = "unsafe-install"
                continue
            plan["snapshots"][str(path)] = src
            plan["planned"][name] = str(path)
            if dest["kind"] == "missing" and name not in plan["add"]:
                plan["add"].append(name)
            elif (dest["kind"] == "file" and src["sha256"] != dest["sha256"]
                  and name not in plan["overwrite"]):
                plan["overwrite"].append(name)
                plan["backup"].append(name)


def restrict_replacements(plan, selected):
    for old, new in list(plan["replacements"].items()):
        if selected.get(old) != new:
            plan["keep"][old] = "no-selected-source"
            del plan["replacements"][old]
            if old in plan["migrate"]:
                del plan["migrate"][old]
                plan["delete"].remove(old)
                plan["backup"].remove(old)


def prepare(args):
    sources = list(option_values(args.command, "--from")) if args.plan_json is None else []
    catalog = not sources or any(option_values(args.command, "--meta"))
    roots = list(selected_roots(args)) if catalog else []
    external = list(external_roots(args, sources))
    aliases = {}
    for root in roots:
        if root.is_symlink() and root.is_dir() and root.resolve().parent == root.parent.resolve():
            rel = root.relative_to(args.agent_root)
            dst = args.store / rel
            if dst.is_symlink():
                if dst.resolve() != (dst.parent / root.resolve().name).resolve():
                    raise RuntimeError(f"foreign installation link: {dst}")
                aliases[dst] = {p.relative_to(root.resolve()): inventory.snapshot(p)
                                for p in distributed(root.resolve())}
            else:
                external.append((rel, root.resolve()))
    files = {str(p.relative_to(args.agent_root)): p
             for root in roots if not root.is_symlink() for p in distributed(root)}
    plan = inventory.build_plan(args.store, args.agent_root, home=args.home,
                                target=args.target, planned=files)
    same_root = args.agent_root.resolve() == args.store.resolve()
    selected = {old: new for old, new in plan["replacements"].items()
                if not same_root and new in plan["planned"]
                and not any(Path(new).is_relative_to(dest) for dest, _ in external)}
    restrict_replacements(plan, selected)
    links = ides.preview(plan, args.store, args.home)
    docs = preview_instructions(plan, args.store, args.home)
    released = set(links["migrated"] + links["retained"])
    pairs = {tuple(pair) for pair in docs["migrated_refs"]}
    # Inventory records the old leaf, not which IDE alias a consumer used.
    # Keep every entry covering a leaf with an outstanding reference.
    def can_release(old, migrated_links):
        return all(p in migrated_links or (p, old) in pairs
                   for p in plan["consumers"].get(old, ()))

    removable = {old: new for old, new in plan["replacements"].items()
                 if can_release(old, released)}
    if released and removable != plan["replacements"]:
        links = ides.preview(dict(plan, replacements=removable), args.store, args.home)
        released = set(links["migrated"] + links["retained"])
    for old, new in removable.items():
        if old in plan["delete"]:
            continue
        if can_release(old, released):
            plan["delete"].append(old)
            plan["backup"].append(old)
            plan["migrate"][old] = new
            del plan["keep"][old]
    originals = archive.PRESERVED
    if (not same_root and args.scope == "a" and os.getenv("AM_DEFAULT_PLAN") == "1"
            and "--from" not in args.command and not any(x.startswith("--from=") for x in args.command)
            and all(plan["keep"].get(old) == "historical-original" for old in originals)):
        candidate = ides.preview(dict(plan, replacements=removable, archive_originals=list(originals)),
                                 args.store, args.home)
        if all(set(plan["consumers"].get(old, ())) <= set(candidate["migrated"])
               for old in originals):
            archive.preview(args, plan)
            links = candidate
    add_external(plan, args.store, external)
    excluded = {p.name for p in roots if p.name in EXCLUDED or p.name.endswith((".pyc", ".pyo"))}
    journal = Journal(args, plan, roots, external, excluded)
    journal.aliases = aliases
    copies = {str(path): {str(rel): info for rel, info in files.items()}
              for path, files in aliases.items()}
    batch = dict(outputs=journal.before, aliases=copies, workspace=journal.config.hex() if journal.config else None,
                 store=str(args.store), home=str(args.home),
                 agent_root=str(args.agent_root), target=str(args.target), agents=args.agents,
                 scope=args.scope, arguments=list(install_arguments(args.command)),
                 packages=args.plan_json, plan=plan, links=links, instructions=docs)
    return journal, batch


def digest(batch):
    return hashlib.sha256(json.dumps(batch, sort_keys=True).encode()).hexdigest()


def check(path, expected):
    if inventory.snapshot(path) != expected:
        raise RuntimeError(f"changed path: {path}")


def backup_path(store, old, info):
    return store / ".agent-install/backups" / info["sha256"] / old


def verified_backup(path, original):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != (original["mode"] & 0o777)):
        return None
    saved = inventory.snapshot(path)
    if saved.get("sha256") == original["sha256"] and path.lstat().st_ctime_ns == info.st_ctime_ns:
        return saved
    return None


def preview_instructions(plan, store, home):
    docs = instructions.preview(plan, store, home)
    docs["reuse"] = {}
    for key, unused in docs["backup"].items():
        original = docs["snapshots"][key]
        # preview picks the first free numbered suffix after the digest.
        base, _, suffix = unused.rpartition(".")
        if not base.startswith(key + ".bak.") or not suffix.isdecimal():
            continue
        for index in range(int(suffix)):
            candidate = f"{base}.{index}" if index else base
            saved = verified_backup(Path(candidate), original)
            if saved:
                docs["backup"][key] = candidate
                docs["reuse"][candidate] = saved
                break
    return docs


def apply_instructions(docs):
    if not docs["reuse"]:
        return instructions.apply(docs)
    # Share the saved snapshots with the normal installer and rollback journal.
    docs.update(saved=dict(docs["reuse"]), written={})
    for key, backup in docs["backup"].items():
        if backup in docs["saved"] and verified_backup(
                Path(backup), docs["snapshots"][key]) != docs["saved"][backup]:
            raise RuntimeError(f"changed backup: {backup}")
    instructions._verify(docs)
    fresh = {k: v for k, v in docs["backup"].items() if v not in docs["saved"]}
    instructions._backups(dict(docs, backup=fresh))
    instructions._install(docs)


def verify_install(args, batch, journal):
    plan = batch["plan"]
    store = args.store
    current = inventory.build_plan(store, args.agent_root, home=args.home, target=args.target)
    for key, before in plan["snapshots"].items():
        path = Path(key)
        if path in journal.after:
            continue
        # The installer may create the modules manifest directory.
        if path == store / ".agent-install/manifests/modules":
            continue
        check(path, before)
    for old, new in plan["replacements"].items():
        if current["replacements"].get(old) != new:
            raise RuntimeError(f"changed ownership or replacement: {old}")
        if set(current["consumers"].get(old, ())) != set(plan["consumers"].get(old, ())):
            raise RuntimeError(f"changed consumers: {old}")
    for old in plan.get("archive", {}).get("originals", ()):
        if (current["keep"].get(old) != "historical-original" or
                set(current["consumers"].get(old, ())) != set(plan["consumers"].get(old, ()))):
            raise RuntimeError(f"changed archive source: {old}")
    restrict_replacements(current, plan["replacements"])
    if preview_instructions(current, store, args.home) != batch["instructions"]:
        raise RuntimeError("instruction plan changed")
    for path, expected in journal.after.items():
        check(path, expected)


def verify_lock(journal):
    lock = journal.args.store / "manifest.lock"
    check(lock, journal.after.get(lock, journal.before[str(lock)]))


def activate(args, batch, journal):
    plan = batch["plan"]
    links, docs = batch["links"], batch["instructions"]
    store = args.store
    verify_install(args, batch, journal)
    info = plan.get("archive")
    if info:
        data, _ = archive.build(args.agent_root)
        if archive.sha(data) != info["sha256"]:
            raise RuntimeError("archive changed after approval")
        archive.verify(store, info, data)
    ides.apply(links)
    apply_instructions(docs)
    for name in links["retained"]:
        check(Path(name), plan["snapshots"][name])
    verified = inventory.build_plan(store, args.agent_root, home=args.home, target=args.target,
                                    migrated=links["retained"])
    for old in plan["delete"]:
        if info and old in info["originals"]:
            if verified["keep"].get(old) != "historical-original" or verified["consumers"].get(old):
                raise RuntimeError(f"unreleased archive source: {old}")
        elif verified["migrate"].get(old) != plan["migrate"][old]:
            raise RuntimeError(f"changed ownership, target or reference: {old}")
        path = store / old
        before = plan["snapshots"][str(path)]
        backup = backup_path(store, old, before)
        guard(backup, store)
        backup.parent.mkdir(parents=True, exist_ok=True)
        check(path, before)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != before["sha256"]:
            raise RuntimeError(f"changed content: {path}")
        if not os.path.lexists(backup):
            with backup.open("xb") as stream:
                os.fchmod(stream.fileno(), before["mode"] & 0o777)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        guard(backup, store)
        if not verified_backup(backup, before):
            raise RuntimeError(f"backup failed: {backup}")
        guard(path, store)
        verify_lock(journal)
        check(path, before)
        if info and old in info["originals"]:
            archive.verify(store, info)
        path.unlink()
        journal.removed(path, before, data)
    verify_lock(journal)


def main(args):
    journal, batch = prepare(args)
    plan = batch["plan"]
    required = plan["delete"] or batch["links"]["actions"] or batch["instructions"]["replace"]
    token = digest(batch)
    if args.dry_run:
        for group in (plan, batch["links"], batch["instructions"]):
            print(json.dumps({k: v for k, v in group.items() if k not in ("snapshots", "planned")},
                             ensure_ascii=False))
        print(f"migration-approval: {token}", flush=True)
    elif (required or args.approve_migration) and args.approve_migration != token:
        raise ValueError("migration approval missing or changed, repeat --dry-run and --approve-migration")
    env = dict(os.environ, HOME=str(args.home), AM_MIGRATION_CHILD="1", PYTHONDONTWRITEBYTECODE="1")
    if args.dry_run:
        command = args.command[1:]
        if "--dry-run" not in command:
            command.append("--dry-run")
        return subprocess.run(command, env=env).returncode
    journal.begin()
    status = None
    try:
        try:
            status = subprocess.run(args.command[1:], env=env).returncode
        finally:
            journal.capture(status == 0)
        if status:
            raise SystemExit(status)
        if required:
            activate(args, batch, journal)
        return 0
    except BaseException:
        try:
            instructions.rollback(batch["instructions"])
        except RuntimeError as error:
            print(error, file=sys.stderr)
        conflicts = ides.rollback(batch["links"])
        if conflicts:
            print(f"rollback conflicts: {conflicts}", file=sys.stderr)
        journal.rollback()
        raise


if __name__ == "__main__":
    try:
        sys.exit(main(parse_args()))
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(f"migration: {error}")

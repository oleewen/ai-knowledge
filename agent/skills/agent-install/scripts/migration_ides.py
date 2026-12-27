"""Switch legacy IDE consumers without modifying store contents."""
import os
import stat
from pathlib import Path

from migration_plan import CATEGORIES, IDES, snapshot


def _tree(path):
    info = snapshot(path)
    entries = {str(path): info}
    if info["kind"] == "directory":
        for child in sorted(path.iterdir()):
            entries.update(_tree(child))
    return entries


def _points_to(path, info, target):
    if info["kind"] != "link":
        return False
    raw = path.parent / info["link_target"]
    try:
        return Path(os.path.normpath(raw)) == target and path.samefile(target)
    except OSError:
        return False


def _identity(directory):
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise RuntimeError(f"unsafe directory: {directory}")
    return [info.st_dev, info.st_ino]


def _guard(result, path):
    for directory in reversed(path.parents):
        key = str(directory)
        if key in result["parents"] and _identity(directory) != result["parents"][key]:
            raise RuntimeError(f"changed directory: {directory}")


def preview(plan, store, home):
    store, home = Path(store).absolute(), Path(home).absolute()
    result = dict(store=str(store), parents={}, targets={}, actions=[], migrated=[], retained=[], keep={}, snapshots={})
    for ide in IDES:
        root = home / ("." + ide)
        modules = root / "modules"
        for name, info in plan["snapshots"].items():
            path = Path(name)
            if info["kind"] != "link" or not path.is_relative_to(root):
                continue
            rel = path.relative_to(root)
            if len(rel.parts) not in (1, 2) or rel.parts[0] not in CATEGORIES:
                continue
            if not _points_to(path, info, store / rel):
                result["keep"][name] = "foreign-link"
                continue
            tree = _tree(store / rel)
            files = [p for p, item in tree.items() if item["kind"] != "directory"]
            parents = {str(Path(p).parent) for p in tree}
            empty = any(p not in parents and item["kind"] == "directory"
                        for p, item in tree.items())
            pinned = [p for p in files if plan["keep"].get(str(Path(p).relative_to(store)))
                      == "historical-original" and tree[p] == plan["snapshots"].get(p)]
            files = [p for p in files if p not in pinned]
            archived = pinned and all(str(Path(p).relative_to(store)) in plan.get("archive_originals", ())
                                      for p in pinned)
            if empty or (not files and not archived) or any(str(Path(p).relative_to(store)) not in plan["replacements"]
                            or tree[p] != plan["snapshots"].get(p) for p in files):
                result["keep"][name] = "unverified-or-mixed"
                continue
            for directory in (home, root, path.parent, store, (store / rel).parent):
                result["parents"][str(directory)] = _identity(directory)
            current = snapshot(modules)
            if current["kind"] != "missing" and not _points_to(modules, current, store / "modules"):
                result["keep"][name] = "modules-conflict"
                continue
            if current["kind"] == "missing" and str(modules) not in result["snapshots"]:
                result["actions"].append(dict(op="create", path=str(modules),
                                              target=str(store / "modules")))
            result["snapshots"][str(modules)] = current
            targets = []
            for file in files:
                new = plan["replacements"][str(Path(file).relative_to(store))]
                source = plan["planned"].get(new, str(store / new))
                result["targets"][new] = plan["snapshots"][source]["sha256"]
                targets.append(new)
            if pinned and not archived:
                result["keep"][name] = "historical-original"
                result["retained"].append(name)
                continue
            result["snapshots"][name] = info
            result["actions"].append(dict(op="remove", path=name, target=info["link_target"],
                                          targets=targets, modules=str(modules), tree=tree,
                                          old=str(store / rel)))
            result["migrated"].append(name)
    return result


def _verify_targets(result, targets):
    store = Path(result["store"])
    for rel in targets:
        path = store / rel
        if (any(parent.is_symlink() for parent in path.parents if parent.is_relative_to(store))
                or snapshot(path).get("sha256") != result["targets"][rel]
                or not os.access(path, os.R_OK)):
            raise RuntimeError(f"unreachable or changed target: {path}")


def _check(path, expected, target=None):
    if snapshot(path) != expected or (target is not None and not _points_to(path, expected, target)):
        raise RuntimeError(f"changed path: {path}")


def apply(preview_result):
    """Apply once after installation. Keep this dict for later rollback."""
    result = preview_result
    if result.get("journal"):
        raise RuntimeError("IDE migration already applied")
    journal = result["journal"] = []
    result["conflicts"] = {}
    expected = result["snapshots"].copy()
    module_root = Path(result["store"]) / "modules"
    try:
        _verify_targets(result, result["targets"])
        for action in result["actions"]:
            name = action["path"]
            path = Path(name)
            _guard(result, path)
            if action["op"] == "create":
                current = snapshot(path)
                # Ordinary installation may already have made this exact link.
                if _points_to(path, current, Path(action["target"])):
                    expected[name] = current
                    continue
                _check(path, expected[name])
                path.symlink_to(action["target"])
                after = snapshot(path)
                if after.get("link_target") != action["target"]:
                    raise RuntimeError(f"changed new link: {path}")
            else:
                _verify_targets(result, action["targets"])
                _guard(result, Path(action["old"]))
                if _tree(Path(action["old"])) != action["tree"]:
                    raise RuntimeError(f"changed legacy tree: {action['old']}")
                modules = action["modules"]
                _check(Path(modules), expected[modules], module_root)
                _guard(result, path)
                _check(path, expected[name], Path(action["old"]))
                path.unlink()
                after = {"kind": "missing"}
            journal.append(dict(path=name, after=after))
            expected[name] = after
        for name, info in expected.items():
            _guard(result, Path(name))
            _check(Path(name), info, module_root if info["kind"] == "link" else None)
        _verify_targets(result, result["targets"])
    except BaseException:
        rollback(result)
        raise


def rollback(preview_result):
    """Undo only recorded changes. Leave external edits in place with evidence."""
    journal = preview_result.get("journal", [])
    conflicts = preview_result.setdefault("conflicts", {})
    while journal:
        entry = journal.pop()
        name = entry["path"]
        path = Path(name)
        try:
            _guard(preview_result, path)
            _check(path, entry["after"])
            before = preview_result["snapshots"][name]
            if before["kind"] == "missing":
                path.unlink()
            else:
                path.symlink_to(before["link_target"])
        except (OSError, RuntimeError) as error:
            conflicts[name] = str(error)
    return conflicts

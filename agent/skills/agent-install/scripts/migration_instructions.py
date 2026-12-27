"""Migrate proven references in global instructions inventoried by migration_plan."""
import hashlib
import os
import stat
import tempfile
from pathlib import Path

from migration_plan import HISTORY, IDES, instruction_refs, _leaves, rule_choices, snapshot


def _explicit(text, match, store, home):
    start = match.start()
    following = text[match.end():match.end() + 1]
    if following and not following.isspace() and following not in "'\"\x60)]>,;:、，。；：）#|":
        return False
    prefixes = [str(store) + "/", "$AGENT_HOME/", "${AGENT_HOME}/"]
    if store == home / ".agents":
        prefixes.extend(("~/.agents/", "$HOME/.agents/", "${HOME}/.agents/"))
    for prefix in prefixes:
        pos = start - len(prefix)
        if text.endswith(prefix, 0, start) and (
                pos == 0 or text[pos - 1].isspace() or text[pos - 1] in "'\"\x60([=<>:：，。"):
            return True
    return False


def _rules_directory(plan, store):
    root = "modules/core/engineering/contracts"
    expected = {old: root + "/" + old.split("/", 1)[1]
                for old in HISTORY if old.startswith("rules/")}
    if not all(plan["replacements"].get(old) == new for old, new in expected.items()):
        return {}
    if {str(p.relative_to(store)) for p in _leaves(store / "rules")} != set(expected):
        return {}
    return expected


def preview(plan, store, home):
    """Return approval data. Offsets count decoded characters, not bytes.

    migrated releases whole documents. migrated_refs releases only the listed
    [absolute consumer, old relative path] pairs, even in mixed documents.
    """
    store, home = Path(store).absolute(), Path(home).absolute()
    result = dict(store=str(store), targets={}, replace=[], backup={}, keep=[],
                  snapshots={}, migrated=[], migrated_refs=[])
    roots = [home, *(home / ("." + ide) for ide in IDES)]
    for root in roots:
        for name in ("AGENTS.md", "CLAUDE.md"):
            path = root / name
            key = str(path)
            info = plan["snapshots"].get(key, {})
            if info.get("kind") != "file":
                continue
            result["snapshots"][key] = info
            text = _read(path, info).decode("utf8", "surrogateescape")
            changed = set()
            kept = len(result["keep"])
            for match in instruction_refs(text):
                old = match.group().rstrip("./")
                row = dict(path=key, offset=match.start(), old=old)
                choices = rule_choices(text, match)
                if choices:
                    result["keep"].extend(dict(row, old=choice, reason="literal-choice")
                                          for choice in choices)
                    continue
                if match.group() == "rules/" and _explicit(text, match, store, home):
                    directory = _rules_directory(plan, store)
                    if directory:
                        for target in directory.values():
                            source = plan["planned"].get(target, str(store / target))
                            result["targets"][target] = plan["snapshots"][source]["sha256"]
                        changed.update(directory)
                        result["replace"].append(dict(row, new="modules/core/engineering/contracts"))
                        continue
                new = plan["replacements"].get(old)
                if not new:
                    result["keep"].append(dict(row, reason=plan["keep"].get(old, "unmapped")))
                elif (match.group() not in (old, old + ".")
                      or not _explicit(text, match, store, home)):
                    result["keep"].append(dict(row, reason="ambiguous-reference"))
                else:
                    source = plan["planned"].get(new, str(store / new))
                    result["targets"][new] = plan["snapshots"][source]["sha256"]
                    changed.add(old)
                    result["replace"].append(dict(row, new=new))
            if changed:
                base = key + ".bak." + info["sha256"][:16]
                backup = base
                index = 0
                while os.path.lexists(backup):
                    index += 1
                    backup = f"{base}.{index}"
                result["backup"][key] = backup
            remaining = {row["old"] for row in result["keep"][kept:]}
            for old in sorted(changed):
                if not any(old == ref or old.startswith(ref + "/") for ref in remaining):
                    result["migrated_refs"].append([key, old])
            if changed and not remaining:
                result["migrated"].append(key)
    return result


def _write(stream, data, info):
    stream.write(data)
    stream.flush()
    os.fchmod(stream.fileno(), stat.S_IMODE(info["mode"]))
    os.fsync(stream.fileno())


def _check(path, expected):
    if path.parent.is_symlink() or snapshot(path) != expected:
        raise RuntimeError(f"changed instruction or backup: {path}")


def _read(path, info):
    _check(path, info)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != info["sha256"]:
        raise RuntimeError(f"content changed: {path}")
    return data


def _publish(path, data, expected, *, restore=None):
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temp = Path(directory) / path.name
        with temp.open("xb") as stream:
            _write(stream, data, restore or expected)
        if restore:
            os.utime(temp, ns=(restore["mtime_ns"], restore["mtime_ns"]))
        written = snapshot(temp)
        _check(path, expected)
        os.replace(temp, path)
        return written


def _backups(result):
    for key, backup in result["backup"].items():
        info = result["snapshots"][key]
        data = _read(Path(key), info)
        fd = os.open(backup, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as stream:
            _write(stream, data, info)
        saved = snapshot(backup)
        if saved.get("sha256") != info["sha256"] or saved["mode"] != info["mode"]:
            raise RuntimeError(f"backup verification failed: {backup}")
        result["saved"][backup] = saved


def _verify(result):
    store = Path(result["store"])
    for rel, digest in result["targets"].items():
        path = store / rel
        if (any((store / parent).is_symlink() for parent in Path(rel).parents)
                or snapshot(path).get("sha256") != digest or not digest):
            raise RuntimeError(f"unreachable replacement: {path}")
    for backup, saved in result["saved"].items():
        _check(Path(backup), saved)
    for key, info in result["snapshots"].items():
        _check(Path(key), result["written"].get(key, info))


def apply(result):
    """Install edits. Keep this same result for rollback after a later failure."""
    if result.get("written"):
        raise RuntimeError("already applied")
    result.update(saved={}, written={})
    _verify(result)
    _backups(result)
    try:
        _install(result)
    except BaseException:
        rollback(result)
        raise


def _install(result):
    for key, backup in result["backup"].items():
        data = _read(Path(backup), result["saved"][backup])
        text = data.decode("utf8", "surrogateescape")
        for row in reversed(result["replace"]):
            if row["path"] == key:
                i = row["offset"]
                text = text[:i] + row["new"] + text[i + len(row["old"]):]
        result["written"][key] = _publish(
            Path(key), text.encode("utf8", "surrogateescape"), result["snapshots"][key])
        _verify(result)


def rollback(result):
    """Restore unmodified outputs, retaining backups and reporting all conflicts."""
    conflicts = []
    for key in reversed(list(result.get("written", {}))):
        backup = result["backup"][key]
        try:
            data = _read(Path(backup), result["saved"][backup])
            _publish(Path(key), data, result["written"][key], restore=result["snapshots"][key])
            del result["written"][key]
        except (RuntimeError, OSError) as error:
            conflicts.append(f"{key} ({backup}): {error}")
    if conflicts:
        raise RuntimeError("rollback conflicts: " + ", ".join(conflicts))

import ctypes
import json
import os
import re
import sys
from argparse import Namespace
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .acceptance import acceptance_errors
from .ownership import locked, read_record, snapshot
from .workspace import digest, in_consensus, is_spec_name, resolve_feature
from .tickets import Snapshot, outside_fences, parse_markdown


def move_exclusive(source, target):
    # POSIX rename alone can replace an empty directory created after preflight.
    libc = ctypes.CDLL(None, use_errno=True)
    name, flag = ("renameatx_np", 4) if sys.platform == "darwin" else ("renameat2", 1)
    rename = getattr(libc, name, None)
    if rename is None:
        raise ValueError("系统不支持排他归档")
    with ExitStack() as stack:
        args = []
        for path in (source, target):
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, fd)
            args.extend((fd, os.fsencode(path.name)))
        if rename(*args, flag):
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error), str(target))


def materials(feature):
    if feature.is_symlink() or not feature.is_dir():
        raise ValueError(f"无效归档目录 {feature}")
    entries = {Path("."): feature.stat().st_ino}
    for path in feature.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"无法安全归档 {path}")
        entries[path.relative_to(feature)] = path.stat().st_ino if path.is_dir() else snapshot(path)
    return entries


def mask_inline_code(line):
    # Outside code an odd backslash escapes only the first tick. Inside
    # code backslashes are literal, so index closers by their full length.
    runs = list(re.finditer(r"(?<!\\)(\\*)(`+)", line))
    nearest = {}
    spans = []
    for run in reversed(runs):
        width = len(run[2])
        escaped = len(run[1]) % 2
        end = nearest.get(width - escaped)
        if end is not None:
            spans.append((run.start(2) + escaped, end))
        nearest[width] = run.end()

    parts = []
    cursor = 0
    for start, end in reversed(spans):
        if start >= cursor:
            parts.extend((line[cursor:start], "CODE"))
            cursor = end
    return "".join(parts) + line[cursor:]


def markdown_prose(text):
    content = text.encode()
    yield from _prose(outside_fences(content, parse_markdown(content)))


def _prose(content):
    paragraph_depth = None
    list_indent = None
    for line in content.decode().splitlines(keepends=True):
        quote = re.match(r"(?: {0,3}>[ \t]?)*", line)[0]
        body = line[len(quote):]
        indent = len(body) - len(body.lstrip(" \t"))
        depth = quote.count(">")
        if depth != paragraph_depth:
            paragraph_depth = None
        if list_indent and (depth != list_indent[0] or body.strip() and indent < list_indent[1]):
            list_indent = None
        # Keep possible list continuations for conservative reference checks.
        if paragraph_depth is None and not list_indent and (indent >= 4 or "\t" in body[:indent]):
            continue
        if marker := re.match(r" {0,3}(?:[-+*]|[0-9]{1,9}[.)])[ \t]+", body):
            list_indent = depth, marker.end()
            body = body[marker.end():]
        elif list_indent:
            body = body[list_indent[1]:]

        # Indented code cannot interrupt a paragraph, at the same quote depth.
        paragraph_depth = None
        if body.strip() and not re.match(r" {0,3}#{1,6}(?:\s|$)", body):
            paragraph_depth = depth
        yield mask_inline_code(line)


def reference_destinations(text):
    # Container markers can recur on each line of a label or destination.
    prose = re.sub(r"(?m)^[ \t]*(?:(?:>|(?:[-+*]|[0-9]{1,9}[.)])[ \t])[ \t]*)*", "", text)
    for definition in re.finditer(r"(?m)^\[(?!\^)(?:\\[^\n]|[^\\\[\]])+\]:[ \t]*\n?", prose):
        destination = re.compile(r"<([^<>\n]*)>|([^\s<>]+)").match(prose, definition.end())
        if not destination:
            raise ValueError("无法判明归档引用目标")
        yield destination[1] if destination[1] is not None else destination[2]


def _original_target(original, moved):
    """Resolve strictly, crossing only verified source directories that moved."""
    if not moved:
        current = original.resolve(strict=True)
        return current, current

    # Keep the logical path at the original location, even when ".." exits
    # an archived directory. Only read bytes from verified archive members.
    current = Path(original.anchor)
    actual = current
    for part in original.parts[1:]:
        if not actual.is_dir():
            raise NotADirectoryError(actual)
        current = current.parent if part == ".." else current / part
        source = next((src for src in moved if current.is_relative_to(src)), None)
        if source is None:
            current = actual = current.resolve(strict=True)
        else:
            if os.path.lexists(source):
                raise ValueError(f"已归档来源被占用 {source}")
            actual = source.parent / "archive" / source.name / current.relative_to(source)
    return current, actual


def check_links(feature, entries, tickets=None, moved=(), *, origin=None):
    proofs = []
    for relative in sorted(entries):
        if relative.suffix != ".md":
            continue
        path = feature / relative
        if tickets and path in tickets:
            text = "".join(_prose(tickets[path].prose))
        else:
            text = "".join(markdown_prose(path.read_text(encoding="utf-8")))
        links = re.findall(r"\]\(<?([^\s)>]+)>?(?:\s+[^)]*)?\)", text)
        links.extend(reference_destinations(text))
        for link in links:
            ref = urlsplit(link)
            if ref.scheme or ref.netloc or not ref.path:
                continue
            name = unquote(ref.path)
            original = (origin or feature) / relative.parent / name
            current, actual = _original_target(original, moved)
            info = actual.stat()
            identity = snapshot(actual) if actual.is_file() else info.st_ino
            proofs.append((str(current), info.st_dev, identity))
    return digest(json.dumps(proofs).encode())


def _check_target(target):
    parent = target.parent
    if (parent.is_symlink() or (parent.exists() and not parent.is_dir())
            or os.path.lexists(target)):
        raise ValueError(f"归档目标冲突 {target}")


def _preflight(feature, target, context=None, moved=()):
    from .recovery.transfer import require_idle

    _check_target(target)
    require_idle(feature)
    entries = materials(feature)
    for name in (".sdd-owner", ".sdd-writer"):
        path = feature / name
        if read_record(path, snapshot(path)):
            raise ValueError("仍有活跃调度者")
    if Path("execution.yaml") in entries:
        from .recovery.baseline import verify_closed
        verify_closed(feature)
    view = Snapshot(feature)
    errors = acceptance_errors(feature, snapshot=view, context=context)
    if errors:
        raise ValueError("；".join(errors))
    return entries, check_links(feature, entries, view.tickets, moved)


def _verify_preflight(feature, target, entries):
    _check_target(target)
    if materials(feature) != entries:
        raise ValueError(f"预检期间 Feature 已改变 {feature}")


def git_candidate(workspace, version):
    """Resolve the enclosing worktree without relying on Git's ambient environment."""
    from .recovery.baseline import git

    for root in (workspace, *workspace.parents):
        marker = root / ".git"
        try:
            marker.lstat()
        except FileNotFoundError:
            continue
        if marker.is_symlink() or Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
            raise ValueError("Git 工作区归属不符")
        head = git(root, "rev-parse", "--verify", "HEAD^{commit}")
        if version != head:
            # A prefix alone is insufficient: it must identify exactly one object.
            if (not isinstance(version, str) or not re.fullmatch("[0-9a-fA-F]{4,64}", version)
                    or not head.startswith(version.lower())
                    or git(root, "rev-parse", "--disambiguate=" + version.lower()) != head):
                raise ValueError("交付版本变化或缩写不唯一")
        return {"root": str(root), "head": head}
    return None


def verify_candidate(workspace, version, rows, *, required=False):
    candidate = git_candidate(workspace, version)
    if required and candidate is None:
        raise ValueError("缺少 Git 候选")
    checked = {workspace}
    for row in rows:
        if "git_candidate" not in row or row["git_candidate"] != candidate:
            raise ValueError("Git 候选与原预检不符")
        # The original parent may now be inside a different worktree.
        parent = Path(row["source"]).parent
        if parent in checked:
            continue
        if (not parent.is_relative_to(workspace) or parent.resolve(strict=True) != parent
                or git_candidate(parent, version) != candidate):
            raise ValueError(f"Git 来源归属变化 {parent}")
        checked.add(parent)


def preflight_checklist(items):
    """Check all approved (source, target, acceptance context) rows without moving."""
    checked = {}
    with ExitStack() as locks:
        for source, target, context in items:
            feature = resolve_feature(Path.cwd(), explicit=source, root=source.parent)
            if feature != source or target != feature.parent / "archive" / feature.name:
                raise ValueError(f"归档清单路径不符 {source} → {target}")
            if feature in checked:
                raise ValueError(f"归档清单重复 {feature}")
            if not isinstance(context, dict):
                raise ValueError(f"缺少验收上下文 {feature}")
            locks.enter_context(locked(feature))
            try:
                candidate = git_candidate(feature.parent, context.get("version"))
                entries, links = _preflight(feature, target, context)
            except (OSError, ValueError, RuntimeError) as exc:
                raise ValueError(f"{feature}: {exc}") from exc
            checked[feature] = target, entries, links, context.get("version"), candidate
        results = []
        for feature, (target, entries, links, version, candidate) in checked.items():
            _verify_preflight(feature, target, entries)
            if git_candidate(feature.parent, version) != candidate:
                raise ValueError("预检期间 Git 候选变化")
            manifest = _manifest(entries)
            results.append(dict(state="completed", source=str(feature), target=str(target),
                                materials=manifest, links=links, version=version, git_candidate=candidate))
        return results


def _manifest(entries):
    return {str(path): list(value) if isinstance(value, tuple) else value
            for path, value in entries.items()}


def _approved(scope, context):
    from .evidence_core import stage

    if (not isinstance(scope, dict) or set(scope) != {"workspace", "task", "sequence"}
            or scope["workspace"] != str(Path.cwd()) or not isinstance(scope["task"], str)
            or type(scope["sequence"]) is not int or not isinstance(context, dict)):
        raise ValueError("归档工作区或预检回执不符")
    history = stage.execute(Namespace(action="evidence-read", workspace=scope["workspace"],
                                      task=scope["task"], current=False))
    if history.get("incomplete"):
        raise ValueError("缺少完整归档预检依据")
    return _approved_records(scope, context, history["records"])


def current_delivery(history):
    """A refusal revokes the whole checklist, including partial progress."""
    delivery = []
    revoked = False
    for record in history:
        if record["stage"] != "delivery":
            continue
        if record["result"] in ("completed", "terminated"):
            raise ValueError("已结束任务不得重新授权")
        if record["result"] == "declined":
            delivery.clear()
            revoked = True
        elif not revoked or record["result"] == "pending":
            revoked = False
            delivery.append(record)
    if revoked:
        raise ValueError("拒绝后须重新批准清单并记录 pending")
    return delivery


def verify_progress(records):
    """Match only the actions before the pinned receipt or ordinary completion."""
    items = records[0]["basis"]
    progress = [r["basis"] for r in records[1:] if r["result"] == "progress"]
    if (records[0]["result"] != "pending" or records[-1]["result"] != "progress"
            or any(r["result"] not in ("progress", "failed", "interrupted") for r in records[1:])
            or len(set(items)) != len(items) or progress != [[item] for item in items]):
        raise ValueError("逐项进度与批准清单不符")


def cleanup_recheck(record):
    if (record["stage"] == "delivery" and record["result"] == "failed"
            and record["basis"] == ["已归档待清理"]):
        return ["清理复核", str(record["sequence"])]
    return None


def _approved_records(scope, context, history):
    from .evidence_core import stage

    if context.get("verified", True) is not True:
        raise ValueError("必要验证未通过")
    records = current_delivery(history)
    if not records or records[0]["result"] != "pending":
        raise ValueError("缺少完整归档预检依据")
    sequence = scope.get("sequence")
    basis = next((r for r in records if r["sequence"] == sequence), None)
    if not basis or basis["result"] != ("pending" if basis is records[0] else "progress"):
        raise ValueError("归档预检记录不符")
    if basis is not records[0]:
        verify_progress(records[:records.index(basis)])
    # The coordinator pins the original receipt independently of the task locator.
    receipt = Path.cwd() / ".sdd" / "evidence" / basis["task"] / f"{sequence:08d}.md"
    if digest(receipt.read_bytes()) != context.get("archive_receipt"):
        raise ValueError("原任务预检回执不符")
    rows = json.loads(basis["basis"][0], object_pairs_hook=stage.unique_fields)
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError("无效归档预检")
    sources = [row.get("source") for row in rows]
    if (not all(isinstance(src, str) for src in sources)
            or len(set(sources)) != len(rows)):
        raise ValueError("归档清单变化，须重新确认")
    done = 0
    cleanup = []
    for index, record in enumerate(records):
        if (record["version"] != context.get("version")
                or record["dependencies"] != basis["dependencies"]):
            raise ValueError("归档授权范围或版本变化")
        if record["sequence"] <= sequence or record["result"] in ("failed", "interrupted"):
            continue
        if done == len(rows) and record["result"] == "progress":
            # A verified retry acknowledges one failure, never a resource action.
            if record["basis"] == cleanup_recheck(records[index - 1]):
                continue
            cleanup.append(record["basis"])
            continue
        if (record["result"] != "progress"
                or record["basis"] != [rows[done].get("target")]):
            raise ValueError("归档进度不符")
        done += 1
    return rows, done, basis, cleanup


def _batch_receipt(locks):
    from .evidence_core.stage import unique_fields

    context = json.loads(os.environ.get("SDD_ACCEPTANCE_CONTEXT", "{}"), object_pairs_hook=unique_fields)
    scope = json.loads(os.environ["SDD_ARCHIVE_TASK"], object_pairs_hook=unique_fields)
    locks.enter_context(locked(Path.cwd() / ".sdd" / "evidence"))
    rows, done, basis, cleanup = _approved(scope, context)
    return context, rows, done, basis, cleanup


def _check_batch(args, locks, context, rows, done):
    from .recovery.transfer import LOG
    from .status import status

    verify_candidate(Path.cwd(), context["version"], rows)
    if args is None:
        feature = None
    else:
        root = Path(args.root or ".sdd").resolve()
        if done >= len(rows):
            raise ValueError("归档清单已完成")
        feature = Path(rows[done]["source"])
        if Path(args.feature).absolute() != feature or feature.parent != root:
            raise ValueError("归档顺序或工作区不符")
    moved = []
    recheck = []
    for index, row in enumerate(rows):
        source = Path(row["source"])
        target = source.parent / "archive" / source.name
        if (not source.is_relative_to(Path.cwd()) or not is_spec_name(source.name)
                or in_consensus(source.parent) or source.parent.name == "archive"
                or source.parent.resolve(strict=True) != source.parent or target.parent.is_symlink()
                or row.get("target") != str(target) or row.get("state") != "completed"
                or row.get("version") != context["version"]):
            raise ValueError(f"归档清单不符 {source}")
        archived = index < done or (index == done and not os.path.lexists(source))
        if archived:
            if os.path.lexists(source):
                raise ValueError(f"已归档来源被占用 {source}")
            moved.append(source)
            location = target
        else:
            _check_target(target)
            location = source
        locks.enter_context(locked(location))
        entries = materials(location)
        manifest = _manifest(entries)
        expected = row.get("materials")
        if not isinstance(expected, dict):
            raise ValueError("缺少归档材料")
        if archived:
            expected = {k: v for k, v in expected.items() if k != LOG}
        if manifest != expected:
            raise ValueError(f"归档材料变化 {location}")
        if archived and status(source.parent, root=source.parent, explicit=target)["state"] != "archived":
            raise ValueError(f"未核实归档状态 {target}")
        if not re.fullmatch("[0-9a-f]{64}", str(row.get("links"))):
            raise ValueError(f"缺少原引用依据 {source}")
        if archived or source != feature:
            recheck.append((source, location, entries, row["links"]))
    # All moved targets must be verified before resolving either side of a cycle.
    for source, location, entries, links in recheck:
        if check_links(location, entries, moved=moved, origin=source) != links:
            raise ValueError(f"原引用变化 {source}")
    if feature is None:
        return
    if feature not in moved:
        resolve_feature(Path.cwd(), explicit=feature, root=root)
    return feature, rows[done], moved, context


def archive(args):
    with ExitStack() as locks:
        if "SDD_ARCHIVE_TASK" in os.environ:
            context, rows, done, _, _ = _batch_receipt(locks)
            feature, row, moved, context = _check_batch(args, locks, context, rows, done)
        else:
            supplied = json.loads(os.environ.get("SDD_ACCEPTANCE_CONTEXT", "{}"))
            if isinstance(supplied, dict) and "archive_receipt" in supplied:
                raise ValueError("缺少归档任务，禁止降级为独立归档")
            feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root or ".sdd")
            locks.enter_context(locked(feature))
            row, moved, context = None, (), None
        target = feature.parent / "archive" / feature.name
        if feature in moved:
            return dict(ok=True, state="archived" if args.apply else "completed", target=str(target))
        entries, links = _preflight(feature, target, context, moved)
        if row and (links != row.get("links") or _manifest(entries) != row["materials"]):
            raise ValueError(f"归档材料或原引用变化 {feature}")
        _verify_preflight(feature, target, entries)
        if args.apply:
            from .recovery.transfer import LOG
            target.parent.mkdir(exist_ok=True)
            move_exclusive(feature, target)
            try:
                if os.path.lexists(feature) or target.parent.is_symlink() or materials(target) != entries:
                    raise ValueError("归档材料已改变")
                if Path(LOG) in entries:
                    temporary = target / LOG
                    if snapshot(temporary) != entries[Path(LOG)]:
                        raise ValueError("恢复材料发生变化")
                    temporary.unlink()
            except (OSError, ValueError, RuntimeError):
                if (not target.parent.is_symlink() and target.is_dir() and not target.is_symlink()
                        and target.stat().st_ino == entries[Path(".")]):
                    move_exclusive(target, feature)
                raise
        return dict(ok=True, state="archived" if args.apply else "completed", target=str(target))

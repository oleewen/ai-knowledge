"""Local POSIX dispatch and ticket ownership."""
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import ctypes
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile

import yaml

from .acceptance import acceptance_errors, requirements_digest
from .tickets import inspect_feature, TicketLoader
from .workspace import resolve_feature, resolve_issue


@contextmanager
def locked(directory):
    try:
        import fcntl
    except ImportError:
        raise ValueError("当前环境缺少 fcntl，无法安全加锁，已拒绝写入") from None

    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError(f"正在写入 {directory}") from None
        yield
    finally:
        os.close(fd)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(path):
    if path.is_symlink():
        raise ValueError(f"拒绝符号链接 {path}")
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_mtime_ns, digest(path.read_bytes())


def verify(path, expected):
    if snapshot(path) != expected:
        raise ValueError(f"外部修改 {path}，停止写入并核查现场")


def atomic_move(src, dst, exchange):
    """Exchange existing entries or publish exclusively. Never fall back to replace."""
    libc = ctypes.CDLL(None, use_errno=True)
    source, target = os.fsencode(src), os.fsencode(dst)
    if sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        flags = 2 if exchange else 4  # RENAME_SWAP / RENAME_EXCL
        result = libc.renamex_np(source, target, flags)
    elif sys.platform == "linux" and hasattr(libc, "renameat2"):
        flags = 2 if exchange else 1  # RENAME_EXCHANGE / RENAME_NOREPLACE
        at_fdcwd = -100
        result = libc.renameat2(at_fdcwd, source, at_fdcwd, target, flags)
    else:
        raise OSError("系统不支持原子交换和排他创建")
    if result:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(dst))


def check_exchange(temp, path, old, new):
    try:
        verify(temp, old)
    except (ValueError, OSError) as conflict:
        try:
            verify(path, new)
            atomic_move(temp, path, True)
            verify(temp, new)
        except (ValueError, OSError) as recovery:
            raise ValueError(f"外部修改，恢复未确认，请核查 {path} 和 {temp}：{recovery}") from conflict
        raise ValueError(f"外部修改，已换回原件 {path}，候选文件保留在 {temp}") from conflict
    verify(path, new)


def publish(path, old, data, guard):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        cleanup = True
        try:
            out.write(data)
            out.flush()
            if old:
                os.fchmod(out.fileno(), path.stat().st_mode & 0o777)
            os.fsync(out.fileno())
            new = snapshot(temp)
            guard()
            verify(path, old)
            atomic_move(temp, path, old is not None)
            cleanup = False
            if old is None:
                verify(path, new)
            else:
                check_exchange(temp, path, old, new)
                cleanup = True
        finally:
            if cleanup:
                temp.unlink(missing_ok=True)
    return new


def publish_pair(lease, old, writer, current, data, guard):
    prior = writer.read_bytes() if current else b"null"
    written = publish(writer, current, data, guard)
    try:
        publish(lease, old, data, lambda: verify(writer, written))
    except OSError:
        # Restore only our own reservation if neither record has changed.
        publish(writer, written, prior, lambda: verify(lease, old))
        raise
    verify(writer, written)


def read_record(path, version):
    if version is None:
        return None
    record = json.loads(path.read_bytes())
    verify(path, version)
    if record is None:
        return None
    keys = {"feature", "workspace", "run", "started_at", "proof"}
    if (not isinstance(record, dict) or set(record) != keys
            or not all(isinstance(v, str) and v for v in record.values())
            or not record["proof"].isascii()
            or not Path(record["workspace"]).is_absolute()):
        raise ValueError(f"调度记录损坏 {path}")
    return record


def dispatch(args):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    lease = feature / ".sdd-owner"
    with locked(feature):
        old = snapshot(lease)
        owner = read_record(lease, old)
        if args.action == "acquire":
            if owner or not args.run.strip():
                raise ValueError("调度权已占用或 run 为空")
            workspace = Path(args.workspace).resolve(strict=True)
            token = secrets.token_urlsafe(32)
            owner = dict(feature=str(feature), workspace=str(workspace), run=args.run,
                         started_at=datetime.now(timezone.utc).isoformat(),
                         proof=digest(token.encode()))
        else:
            token = os.environ.get("SDD_TOKEN", "")
            if not owner or not token or not secrets.compare_digest(
                    owner["proof"], digest(token.encode())):
                raise ValueError("调度凭据无效")
            workspace = Path(owner["workspace"])

        writer = workspace / ".sdd-writer"
        with locked(workspace) if workspace != feature else nullcontext():
            current = snapshot(writer)
            record = read_record(writer, current)
            if args.action == "acquire":
                if record:
                    raise ValueError("工作区已有写入者")
            elif record != owner or owner["feature"] != str(feature):
                raise ValueError("工作区归属冲突")
            versions = graph_snapshot(feature)
            graph = inspect_feature(feature)
            if not graph["ok"]:
                return graph

            def guard():
                verify(lease, old)
                verify(writer, current)
                if graph_snapshot(feature) != versions:
                    raise ValueError("工单图有外部修改")

            guard()
            if args.action == "acquire":
                data = json.dumps(owner).encode()
                publish_pair(lease, old, writer, current, data, guard)
                return dict(ok=True, token=token)
            if args.action in ("claim", "update"):
                path = resolve_issue(feature, args.issue)
                return change(args, owner, token, graph, path, versions, guard)
            if any(s in ("claimed", "implemented") for s in graph["statuses"].values()):
                raise ValueError("先处理活动认领再释放调度权")
            publish_pair(lease, old, writer, current, b"null", guard)
            return dict(ok=True)


def graph_snapshot(feature):
    paths = [feature / "spec.md", feature / "plan.md", *(feature / "issues").glob("*.md")]
    return {p: snapshot(p) for p in paths}


def signature(token, key, claim):
    data = json.dumps([key, claim], sort_keys=True).encode()
    return hmac.digest(token.encode(), data, "sha256").hex()


def change(args, owner, token, graph, path, versions, guard):
    old = versions[path]
    raw = path.read_bytes()
    verify(path, old)
    nl = b"\r\n" if raw.startswith(b"---\r\n") else b"\n"
    head, sep, body = raw[len(nl)+3:].partition(nl + b"---" + nl)
    if not sep:
        raise ValueError("工单头换行不一致")
    ticket = yaml.load(head, Loader=TicketLoader)
    if ticket["status"] != graph["statuses"].get(ticket["id"]):
        raise ValueError("工单旧状态不符")
    if args.action == "update":
        if (str(old[1]), old[2]) != (args.mtime_ns, args.sha256):
            raise ValueError("工单版本已变化")
        transition(args, owner, token, ticket, graph, path)
    else:
        start_claim(args, owner, token, ticket, graph)
    header = yaml.safe_dump(ticket, allow_unicode=True, sort_keys=False).rstrip("\n")
    data = b"---" + nl + header.encode().replace(b"\n", nl) + sep + body
    new = versions[path] = publish(path, old, data, guard)
    guard()
    return dict(ok=True, status=ticket["status"], mtime_ns=str(new[1]), sha256=new[2])


def start_claim(args, owner, token, ticket, graph):
    key = ticket["id"]
    if key not in graph["ready"] or ticket.get("claim"):
        raise ValueError(f"{key} 不可认领，未满足依赖 {graph['waiting'].get(key, [])}")
    if not args.worker.strip() or not args.base.strip():
        raise ValueError("实施者和基线不可为空")
    claim = dict(run=owner["run"], worker=args.worker, base=args.base,
                 workspace=owner["workspace"], started_at=datetime.now(timezone.utc).isoformat())
    if args.branch:
        claim["branch"] = args.branch
    claim["requirements_digest"] = requirements_digest(Path(owner["feature"]), key)
    claim["signature"] = signature(token, key, claim)
    ticket.update(status="claimed", claim=claim)


def require_acceptance(path, ticket):
    errors = acceptance_errors(path.parent.parent, ticket["id"])
    if errors:
        raise ValueError("；".join(errors))


def transition(args, owner, token, ticket, graph, path):
    allowed = {
        "claimed": {"implemented", "blocked", "resolved", "pending"},
        "implemented": {"blocked", "resolved", "pending"},
        "blocked": {"pending"},
        "resolved": {"pending"},
    }
    previous = ticket["status"]
    if previous != args.previous or args.to not in allowed.get(previous, ()):
        raise ValueError(f"非法迁移或旧值不符 {previous} → {args.to}")
    key = ticket["id"]
    if previous in ("claimed", "implemented"):
        claim = ticket.get("claim")
        if not isinstance(claim, dict):
            raise ValueError("缺失认领记录")
        fields = dict(claim)
        proof = fields.pop("signature", None)
        if (fields.get("run") != owner["run"] or fields.get("worker") != args.worker
                or proof != signature(token, key, fields)):
            raise ValueError("认领归属不符")
    if args.to in ("implemented", "resolved"):
        if fields.get("requirements_digest") != requirements_digest(path.parent.parent, key):
            raise ValueError("认领后需求变化，须评估影响并重新认领")
        if key in graph["unmet_dependencies"]:
            raise ValueError("前置未满足")
        if args.to == "resolved":
            require_acceptance(path, ticket)
    else:
        if not (args.reason or "").strip():
            raise ValueError("需要原因")
        if previous == "resolved":
            ticket["reopen_id"] = secrets.token_hex(16)
        ticket["reason"] = args.reason
        if args.to == "blocked":
            if not (args.unblock_when or "").strip():
                raise ValueError("需要解除条件")
            ticket["unblock_when"] = args.unblock_when
        else:
            ticket.pop("unblock_when", None)
            ticket.pop("claim", None)
    ticket["status"] = args.to

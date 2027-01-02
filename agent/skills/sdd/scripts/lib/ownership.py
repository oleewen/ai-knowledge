"""Local POSIX dispatch and ticket ownership."""
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import ctypes
import hmac
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

import yaml

from .acceptance import acceptance_errors, requirements_digest
from .tickets import Snapshot, inspect_feature, TicketLoader
from .workspace import digest, read_record, resolve_feature, resolve_issue, snapshot, verify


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


class RestoredExchange(ValueError):
    """The foreign original is back in place and our candidate was identified."""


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
        raise RestoredExchange(f"外部修改，已换回原件 {path}，候选文件保留在 {temp}") from conflict
    verify(path, new)


def publish(path, old, data, guard, *, on_move=None, prepared=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        cleanup = None
        try:
            out.write(data)
            out.flush()
            if old:
                os.fchmod(out.fileno(), path.stat().st_mode & 0o777)
            os.fsync(out.fileno())
            new = cleanup = snapshot(temp)
            if prepared:
                prepared(new)
                verify(temp, new)
            guard()
            verify(path, old)
            verify(temp, new)
            try:
                atomic_move(temp, path, old is not None)
                cleanup = None
                if on_move:
                    on_move()
                if old is None:
                    verify(path, new)
                else:
                    check_exchange(temp, path, old, new)
                    cleanup = old
            except RestoredExchange:
                raise
            except BaseException as error:
                # A move may have completed before an interruption was reported.
                if old is None or snapshot(temp) == new:
                    raise
                cleanup = None
                try:
                    verify(temp, old)
                    verify(path, new)
                    atomic_move(temp, path, True)
                    verify(path, old)
                    verify(temp, new)
                except (OSError, ValueError) as recovery:
                    raise ValueError(f"恢复未确认，请核查 {path} 和 {temp}：{recovery}") from error
                cleanup = new
                raise
        finally:
            if cleanup:
                verify(temp, cleanup)
                temp.unlink(missing_ok=True)
    return new


def publish_pair(lease, old, writer, current, data, guard):
    prior = writer.read_bytes() if current else b"null"
    written = publish(writer, current, data, guard)
    try:
        reserved = publish(lease, old, data, lambda: verify(writer, written))
    except OSError:
        # Restore only our own reservation if neither record has changed.
        publish(writer, written, prior, lambda: verify(lease, old))
        raise
    verify(writer, written)
    return reserved, written


def verified_claim(ticket, owner, token):
    if ticket["status"] not in ("claimed", "implemented"):
        raise ValueError("需要活动认领")
    fields = dict(ticket["claim"])
    proof = fields.pop("signature")
    # On interrupted single recovery the new owner signs the entire
    # already published claim instead of publishing the ticket twice.
    if owner.get("mode") == "single" and "resumed_claim" in owner:
        valid = owner["resumed_claim"] == signature(
            token, "resume:" + ticket["id"], ticket["claim"])
    else:
        valid = proof == signature(token, ticket["id"], fields)
    if fields["run"] != owner["run"] or fields["workspace"] != owner["workspace"] or not valid:
        raise ValueError("认领归属不符")
    return fields


def workspace_head(workspace):
    result = subprocess.run(["git", "-C", str(workspace), "rev-parse", "--show-toplevel", "--verify", "HEAD"],
                            capture_output=True, text=True,
                            env={k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "SDD_"))})
    lines = result.stdout.splitlines()
    if result.returncode or len(lines) != 2 or Path(lines[0]).resolve() != workspace:
        raise ValueError("无法确认工作区 HEAD，请显式提供 --base")
    return lines[1]


def dispatch(args, *, startup=None, check=None):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    lease = feature / ".sdd-owner"
    acquiring = args.action in ("acquire", "single-claim")
    with locked(feature):
        from .recovery.transfer import require_idle
        require_idle(feature)
        assigning = acquiring or args.action == "claim"
        if assigning:
            from .publish import require_complete
            require_complete(feature, locked=True)
        old = snapshot(lease)
        owner = read_record(lease, old)
        if acquiring:
            if args.action == "single-claim" and args.run is None:
                args.run = secrets.token_hex(16)
            if owner or not args.run.strip():
                raise ValueError("调度权已占用或 run 为空")
            workspace = Path(args.workspace).resolve(strict=True)
            token = os.environ["SDD_TOKEN"] if startup else secrets.token_urlsafe(32)
            from .recovery.session import verified_identity
            owner = dict(session=verified_identity(), feature=str(feature), workspace=str(workspace), run=args.run,
                         started_at=datetime.now(timezone.utc).isoformat(),
                         mode="single" if args.action == "single-claim" else "dispatch",
                         proof=digest(token.encode()))
            if startup:
                owner["startup"] = startup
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
            if acquiring:
                if record:
                    raise ValueError("工作区已有写入者")
            elif record != owner or owner["feature"] != str(feature):
                raise ValueError("工作区归属冲突")
            if args.action == "claim" and owner.get("mode") != "dispatch":
                raise ValueError("单票或旧版占用须先释放，再取得编排权")
            versions = graph_snapshot(feature)
            tickets = Snapshot(feature)
            graph = inspect_feature(feature, snapshot=tickets)
            if not graph["ok"]:
                return graph

            if check:
                check()
            check_checkout = None

            def verify_owner():
                verify(lease, old)
                verify(writer, current)
                if graph_snapshot(feature) != versions:
                    raise ValueError("工单图有外部修改")

            def guard():
                if assigning:
                    require_complete(feature, locked=True)
                if check_checkout:
                    check_checkout()
                verify_owner()

            guard()
            active = any(state in ("claimed", "implemented", "integrated")
                         or "repair" in tickets.get(tickets.resolve(key)).header
                         for key, state in graph["statuses"].items())
            if acquiring and active:
                raise ValueError("存在未结束的认领，须核查原占用")
            execution = feature / "execution.yaml"
            if versions[execution] and args.action != "release":
                from .recovery.baseline import instance, verify_closed
                from .tickets import execution_records
                if acquiring:
                    verify_closed(feature)
                elif instance(owner) in execution_records(feature):
                    raise ValueError("本次已封存，先核实并完成释放")

            def release():
                checked = guard
                if versions[execution]:
                    from .recovery.baseline import seal
                    checked = seal(feature, owner, token, versions, guard)
                publish_pair(lease, old, writer, current, b"null", checked)

            if args.action == "acquire":
                data = json.dumps(owner).encode()
                publish_pair(lease, old, writer, current, data, guard)
                return dict(ok=True, token=token)
            if args.action != "release":
                if args.action == "single-claim" and len(graph["statuses"]) != 1:
                    raise ValueError("单票操作要求全图只有一张工单")
                if args.action == "single-claim":
                    if args.issue is None:
                        args.issue = next(iter(graph["statuses"]))
                    if args.base is None:
                        args.base = workspace_head(workspace)
                path = resolve_issue(feature, args.issue)
                if args.action in ("claim", "single-update"):
                    for key, status in graph["statuses"].items():
                        if status not in ("claimed", "implemented"):
                            continue
                        if args.action == "single-update" and tickets.resolve(key) != path:
                            raise ValueError("仍有其他活动认领，不能自动释放")
                        if args.action == "claim":
                            claim = verified_claim(tickets.get(tickets.resolve(key)).header, owner, token)
                            if not isinstance(claim, dict) or claim.get("single"):
                                raise ValueError("先核实并结束单票认领再编排")
                open_repair = False
                if args.action in ("integrate", "assess"):
                    from .integration import clean_head, verify_repair_tip
                    header = tickets.get(path).header
                    branch = header.get("claim", {}).get("branch")
                    if args.action == "integrate" and owner.get("startup"):
                        from .startup import outstanding_serial, prepared
                        _, pin = prepared(owner, token, feature)
                        if (branch != pin["checkout"]["branch"]
                                and outstanding_serial(feature, owner, token, graph)):
                            raise ValueError("串行票尚未核实交回")

                    def check_checkout():
                        if clean_head(workspace, branch)[1] != args.expected_head:
                            raise ValueError("登记前集成头变化")
                        if args.action == "integrate" and "repair" in header:
                            verify_repair_tip(workspace, header["repair"], args.expected_head)
                elif args.action == "claim":
                    isolated = False
                    if owner.get("startup"):
                        from .startup import prepared, require_verified_base
                        if not check or not getattr(args, "allocation", None):
                            raise ValueError("已准备的编排须通过 start 核实工作区与资源")
                        _, pin = prepared(owner, token, feature)
                        isolated = args.branch != pin["checkout"]["branch"]
                    if "repair" in tickets.get(path).header:
                        from .integration import repair_start
                        open_repair = True

                        def check_checkout():
                            repair_start(args, tickets.get(path).header, owner, token, graph, create=open_repair)
                    elif "integrated_heads" in graph:
                        from .integration import require_serial_start
                        issue = tickets.get(path).header["id"]

                        def check_checkout():
                            if isolated:
                                require_verified_base(workspace, graph, pin, args.base)
                            else:
                                require_serial_start(args, owner, graph, issue)

                def pin_landing(validate):
                    nonlocal check_checkout
                    check_checkout = validate

                def before_advance():
                    verify_owner()
                    if check and not moved:
                        check()

                moved = False
                status, data = prepare_change(args, owner, token, graph, path, versions,
                                              before_advance, pin_landing)
                if args.action in ("integrate", "assess") and check:
                    check()  # The host's landing checks may have changed baseline evidence.
                if data is None:
                    guard()
                    return dict(ok=True, status=status, decision=args.decision)
                if acquiring:
                    old, current = publish_pair(lease, old, writer, current,
                                                json.dumps(owner).encode(), guard)
                if open_repair:
                    guard()
                    open_repair = False

                def mark_moved():
                    nonlocal moved
                    moved = True

                def before_publish():
                    guard()
                    # The host snapshot includes the old ticket, so only recheck it before the swap.
                    if args.action in ("integrate", "assess") and check:
                        check()

                try:
                    new = versions[path] = publish(path, versions[path], data, before_publish, on_move=mark_moved)
                except (OSError, ValueError) as error:
                    if acquiring:
                        # Before the swap, an external graph edit must not strand a new lease.
                        # After a swap, require a confirmed restoration or the original bytes.
                        def own_reservation():
                            verify(lease, old)
                            verify(writer, current)
                            if moved and not isinstance(error, RestoredExchange):
                                verify(path, versions[path])

                        publish_pair(lease, old, writer, current, b"null", own_reservation)
                    raise
                guard()
                result = dict(ok=True, status=status, mtime_ns=str(new[1]), sha256=new[2])
                if acquiring:
                    result["token"] = token
                if args.action == "single-update" and status != "implemented":
                    release()
                return result
            if active:
                raise ValueError("先处理活动认领再释放调度权")
            release()
            return dict(ok=True)


def graph_snapshot(feature):
    paths = list((feature / "issues").glob("*.md"))
    paths.append(feature / "execution.yaml")
    return {p: snapshot(p) for p in paths}


def signature(token, key, claim):
    data = json.dumps([key, claim], sort_keys=True).encode()
    return hmac.digest(token.encode(), data, "sha256").hex()


def prepare_change(args, owner, token, graph, path, versions, guard, pin):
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
    if (str(old[1]), old[2]) != (args.mtime_ns, args.sha256):
        raise ValueError("工单版本已变化")
    if args.action == "assess":
        from .integration import assess
        if not assess(args, ticket, owner, token, graph, path):
            return ticket["status"], None
    elif args.action == "integrate":
        from .integration import integrate
        body = integrate(args, ticket, owner, token, graph, path, body, nl, guard, pin)
    elif args.action.endswith("update"):
        transition(args, owner, token, ticket, graph, path)
    else:
        start_claim(args, owner, token, ticket, graph)
    header = yaml.safe_dump(ticket, allow_unicode=True, sort_keys=False).rstrip("\n")
    data = b"---" + nl + header.encode().replace(b"\n", nl) + sep + body
    return ticket["status"], data


def start_claim(args, owner, token, ticket, graph):
    key = ticket["id"]
    if key not in graph["ready"] or ticket.get("claim"):
        raise ValueError(f"{key} 不可认领，未满足依赖 {graph['waiting'].get(key, [])}")
    if not args.worker.strip() or not args.base.strip():
        raise ValueError("实施者和基线不可为空")
    claim = dict(run=owner["run"], worker=args.worker, base=args.base,
                 workspace=owner["workspace"], started_at=datetime.now(timezone.utc).isoformat())
    if "repair" in ticket:
        if args.action != "claim":
            raise ValueError("修复须由原编排方认领")
        from .integration import bind_repair
        claim["repair"] = bind_repair(ticket, args, owner, token, graph)
    if args.action == "single-claim":
        claim["single"] = True
    if getattr(args, "allocation", None):
        claim["allocation"] = args.allocation
    if args.branch:
        claim["branch"] = args.branch
    claim["requirements_digest"] = requirements_digest(Path(owner["feature"]), key)
    claim["signature"] = signature(token, key, claim)
    ticket.update(status="claimed", claim=claim)


def require_acceptance(path, ticket, *, final=False):
    errors = acceptance_errors(path.parent.parent, ticket["id"], final=final)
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
    single = args.action == "single-update" or owner.get("mode") == "single"
    if owner.get("mode") != "dispatch" and previous not in ("claimed", "implemented"):
        raise ValueError("仅编排占用可重开或解除阻塞")
    if single and previous not in ("claimed", "implemented"):
        raise ValueError("单票更新需要活动的单票认领")
    if previous in ("claimed", "implemented"):
        fields = verified_claim(ticket, owner, token)
        if fields["worker"] != args.worker:
            raise ValueError("认领归属不符")
        if single and fields.get("single") is not True:
            raise ValueError("编排认领须用 update 更新")
    if args.to in ("implemented", "resolved"):
        if fields.get("requirements_digest") != requirements_digest(path.parent.parent, key):
            raise ValueError("认领后需求变化，须评估影响并重新认领")
        if key in graph["unmet_dependencies"]:
            raise ValueError("前置未满足")
        if args.to == "resolved":
            require_acceptance(path, ticket, final=fields.get("single") or args.action == "single-update")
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

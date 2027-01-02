"""Coordinator-only composition. No independent progress journal."""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml

from .acceptance import requirements_digest
from .evidence_core.requirements import evidence_record, verified_references
from .dispatch import key_conflicts, string_keys, unique_fields
from .ownership import dispatch, graph_snapshot, locked, publish, signature, verified_claim
from .recovery.baseline import checkout, checksum, dirty, document_versions, git
from .recovery.baseline import execution, materials
from .recovery.session import session_command
from .recovery.transfer import require_idle
from .tickets import Snapshot, execution_records, inspect_feature, load_ticket
from .workspace import digest, export_materials, read_record, resolve_feature, resolve_issue, snapshot


# Installed only by a compatible trusted host, never supplied on stdin.
def COMPLETION_POLICY(feature, head):
    from .completion_host import bind
    return bind(feature, head)


def command(args):
    data = json.load(sys.stdin, object_pairs_hook=unique_fields)
    if args.operation not in ("prepare", "start"):
        return review(args, data)
    required = {"workspace", "run", "base"}
    optional = dict(revision=None, authorized=False, host_confirmed=False)
    if args.operation == "prepare":
        required.update(("scope", "mode"))
    else:
        required.update(("worker", "evidence"))
        optional.update(branch=None, single=None, until="baseline", mtime_ns=None,
                        sha256=None, returned=None, resources={}, resource_version=1)
        args.exited_worker = None
    if (not isinstance(data, dict) or not required <= data.keys()
            or data.keys() - required - optional.keys()):
        raise ValueError(f"须提供 {sorted(required)} 且不能含未知字段")
    for key, value in {**optional, **data}.items():
        if key == "resources":
            if not isinstance(value, dict) or not all(v and string_keys(v) for v in value.values()):
                raise ValueError("每票须声明非空资源键数组")
        elif key == "resource_version":
            if type(value) is not int or value not in (1, 2):
                raise ValueError("资源版本无效")
        elif key in ("authorized", "host_confirmed"):
            if type(value) is not bool:
                raise ValueError("授权与宿主复核须用布尔值")
        elif key == "mtime_ns" and type(value) is int:
            value = str(value)
        elif value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"{key} 须为非空字符串")
        elif value is None and key in required:
            raise ValueError(f"{key} 不可为空")
        setattr(args, key, value)
    if args.operation == "prepare":
        if args.scope not in ("single", "multiple", "open") or args.mode not in ("serial", "parallel"):
            raise ValueError("须选择完整范围与模式")
        return prepare(args)
    if args.until not in ("worktree", "claim", "baseline"):
        raise ValueError("无效停止步骤")
    return start(args)


def inspect(args):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    lease = feature / ".sdd-owner"
    owner = read_record(lease, snapshot(lease))
    if args.operation in ("prepare", "start"):
        from .publish import require_complete
        require_complete(feature)
    session = session_command(args)
    token = os.environ.get("SDD_TOKEN", "")
    if not token.isascii() or len(token) < 32:
        raise ValueError("主 Agent 须预置本轮独立随机 SDD_TOKEN")
    if owner and (owner["run"] != args.run or owner["proof"] != digest(token.encode())
                  or session["action"] not in ("manual", "continue") or not owner.get("startup")):
        raise ValueError("原占用或身份不符，返回匹配版本核查")
    graph = inspect_feature(feature)
    if not graph["ok"] or not graph["statuses"]:
        raise ValueError("须先核实工单图")
    return feature, owner, token, graph


def approve(args, inputs):
    revision = checksum(inputs)
    if args.apply and not (args.authorized and args.host_confirmed and args.revision == revision):
        raise ValueError("须复核授权、宿主及预览版本")
    return revision


def versions(feature, main):
    return {str(p): snapshot(p) for p in [*graph_snapshot(feature), feature / ".sdd-owner",
                                          main / ".sdd-writer"]}


def origin_pin(args, feature, main):
    return dict(base=args.base, mode=args.mode, scope=args.scope, run=args.run,
                feature=str(feature), main=str(main), checkout=checkout(main),
                documents=document_versions(feature))


def prepare(args):
    feature, owner, token, graph = inspect(args)
    main = Path(args.workspace).resolve(strict=True)
    single = args.scope == "single"
    if single and (len(graph["statuses"]) != 1 or args.mode != "serial"):
        raise ValueError("独立单票仅限完整单票串行")
    if not owner and read_record(main / ".sdd-writer", snapshot(main / ".sdd-writer")):
        raise ValueError("工作区已有写入者")

    def origin():
        return origin_pin(args, feature, main)

    pin = origin()
    stamp = signature(token, "prepare", pin)
    startup = json.dumps([pin, stamp], sort_keys=True)
    if owner and (owner["workspace"] != str(main) or owner["startup"] != startup):
        raise ValueError("准备起点、归属或规格已变化")
    before = versions(feature, main)

    def check():
        if (origin() != pin or before != versions(feature, main)
                or git(main, "rev-parse", "HEAD") != args.base
                or dirty(main, main, feature, "evidence", execution_records(feature), token)):
            raise ValueError("工作区或输入漂移，保留现场")

    if not owner:
        check()
    elif git(main, "merge-base", args.base, "HEAD") != args.base:
        raise ValueError("集成分支偏离准备起点")
    revision = approve(args, [startup, before])
    if args.apply and not owner and not single:
        args.action = "acquire"
        result = dispatch(args, startup=startup, check=check)
        if not result["ok"]:
            return result
        owner = True
    return dict(ok=True, revision=revision, completed=["acquire"] if owner else [],
                next="start" if owner or single else "acquire", origin=args.base)


def prepared(owner, token, feature):
    if not owner:
        raise ValueError("须先 prepare")
    pair = json.loads(owner["startup"])
    if (not isinstance(pair, list) or len(pair) != 2 or not isinstance(pair[0], dict)
            or signature(token, "prepare", pair[0]) != pair[1]):
        raise ValueError("准备签名不符")
    pin = pair[0]
    main = Path(owner["workspace"])
    if (pin["feature"] != str(feature) or pin["main"] != str(main)
            or pin["run"] != owner["run"] or pin["checkout"] != checkout(main)
            or pin["documents"] != document_versions(feature)):
        raise ValueError("准备现场变化")
    return main, pin


def check_resources(args, feature, owner, token, graph, ticket, pin, work, records):
    key = ticket["id"]
    main = Path(owner["workspace"])
    parallel = work != main
    live, _ = materials(feature, records, token, owner)

    def serial_anchor(active, fields):
        anchor = live.get(active["claim"]["signature"])
        if (not anchor or anchor.get("issue") != active["id"]
                or anchor["source"] != pin["checkout"] or anchor["integration"] != pin["checkout"]
                or anchor["workspace"] != str(main) or anchor["base"] != fields["base"]
                or anchor.get("documents") != pin["documents"]
                or anchor["requirements"] != requirements_digest(feature, active["id"])):
            raise ValueError("串行在途基线不符")
        return anchor

    busy = {other for other, status in graph["statuses"].items()
            if other != key and status in ("claimed", "implemented")}
    serial = None
    if not parallel and (busy or any(a["workspace"] != str(main) for a in live.values())):
        if ticket["status"] != "claimed":
            raise ValueError("转并行后集成分支专用")
        serial = serial_anchor(ticket, verified_claim(ticket, owner, token))
    returned = set((args.returned or "").split(","))
    for signature_id, anchor in live.items():
        previous = anchor.get("issue")
        if previous == key and ticket.get("claim", {}).get("signature") != signature_id:
            raise ValueError("本票已有执行历史，须核实退出及恢复依据")
        if anchor["workspace"] == str(work) and previous != key:
            if (parallel or previous not in returned
                    or graph["statuses"].get(previous) not in ("integrated", "resolved")
                    or anchor["integration"] != pin["checkout"]
                    or git(main, "merge-base", anchor["base"], args.base) != anchor["base"]):
                raise ValueError("须核实前票集成与工作区交回")
    for other in sorted(busy):
        active = load_ticket(feature, resolve_issue(feature, other))
        fields = verified_claim(active, owner, token)
        if fields.get("branch") in (None, args.branch):
            raise ValueError("尚有在途认领")
        if fields["branch"] == pin["checkout"]["branch"]:
            if serial:
                raise ValueError("串行在途基线不符")
            serial = serial_anchor(active, fields)
    # Replaying the original main-tree allocation adds no resource reservation.
    if (busy and parallel) or args.resources:
        if set(args.resources) != busy | {key}:
            raise ValueError("须按票号复核全部在途资源")
        occupied = {r for k in busy for r in args.resources[k]}
        if key_conflicts(occupied, args.resources[key], physical=args.resource_version == 2):
            raise ValueError("在途资源冲突")
    return serial


def outstanding_serial(feature, owner, token, graph):
    """A released or blocked claim alone does not prove a verified landing."""
    live, _ = materials(feature, execution_records(feature), token, owner)
    heads = graph.get("integrated_heads", {})
    return [anchor.get("issue", "未知票") for anchor in live.values()
            if anchor["workspace"] == owner["workspace"] and anchor.get("issue") not in heads]


def require_verified_base(main, graph, pin, base):
    heads = graph.get("integrated_heads", {})
    integrated = {key for key, state in graph["statuses"].items() if state == "integrated"}
    if heads.keys() != integrated or base not in (set(heads.values()) or {pin["base"]}):
        raise ValueError("须从最近核实的集成提交开工")
    for previous in heads.values():
        git(main, "merge-base", "--is-ancestor", previous, base)


def evidenced_advance(feature, main, owner, token, graph, records, base, head):
    if git(main, "merge-base", base, head) != base:
        return False
    view = Snapshot(feature)
    advances = {}
    for key, state in graph["statuses"].items():
        if state not in ("implemented", "integrated", "resolved"):
            continue
        peer = view.get(view.resolve(key))
        claim = peer.header.get("claim") or {}
        proof = claim.get("signature")
        anchor = records.get(proof)
        if (not anchor or anchor.get("issue") != key or claim.get("run") != owner["run"]
                or claim.get("workspace") != str(main)
                or proof != signature(token, key, {k: v for k, v in claim.items() if k != "signature"})
                or anchor["integration"] != checkout(main) or anchor["base"] != claim.get("base")
                or anchor.get("documents") != document_versions(feature)
                or verified_references(view, key) is None):
            continue
        report = evidence_record(peer.blocks)
        end = report.get("version")
        if (not isinstance(end, str) or report.get("dirty") != "clean"
                or report.get("requirements") != anchor["requirements"]):
            continue
        advances.setdefault(end, []).append(anchor)

    # Only follow exact evidence endpoints. Git ancestry alone cannot bridge a gap.
    while head != base:
        parents = set()
        for anchor in advances.get(head, ()):
            start = anchor["base"]
            source = Path(anchor["workspace"])
            if start == head or source == main or checkout(source) != anchor["source"]:
                continue
            tip = git(source, "rev-parse", "HEAD")
            if tip == start or git(main, "merge-base", start, tip) != start:
                continue
            if tip == head or git(main, "show", "-s", "--format=%P", head) == f"{start} {tip}":
                parents.add(start)
        if len(parents) != 1:
            return False
        head = parents.pop()
    return True


def start(args):
    feature, owner, token, graph = inspect(args)
    acquiring = owner is None
    if acquiring and args.single:
        request = SimpleNamespace(**vars(args), mode="serial", scope="single")
        request.apply = False
        if prepare(request)["revision"] != args.single:
            raise ValueError("独立单票准备版本失效")
        main = Path(args.workspace).resolve(strict=True)
        pin = origin_pin(request, feature, main)
        owner = dict(workspace=str(main), run=args.run, mode="single",
                     startup=json.dumps([pin, signature(token, "prepare", pin)], sort_keys=True))
    main, pin = prepared(owner, token, feature)
    if bool(args.single) != (pin["scope"] == "single") or (args.single and len(graph["statuses"]) != 1):
        raise ValueError("单票与编排范围不符")
    path = resolve_issue(feature, args.issue)
    before = versions(feature, main)
    if not before.get(str(path)):
        raise ValueError("工单版本缺失")
    _, mtime, sha = before[str(path)]
    version = dict(mtime_ns=str(mtime), sha256=sha)
    if args.apply and (args.mtime_ns, args.sha256) != (str(mtime), sha):
        raise ValueError("须复核票版本")
    ticket = load_ticket(feature, path)
    key = ticket["id"]
    if key != args.issue or not args.worker.strip():
        raise ValueError("须明确票号和实施者")
    work = Path(args.workspace).absolute()
    parallel = work != main
    expanding = parallel and pin["mode"] == "serial"
    if (work.resolve() != work or (pin["mode"] == "parallel" and not parallel)
            or expanding and (args.single or owner.get("mode") != "dispatch")
            or parallel and (main in work.parents or work in main.parents)):
        raise ValueError("工作树隔离或路径不符")
    if not parallel:
        if args.branch and args.branch != pin["checkout"]["branch"]:
            raise ValueError("串行分支不符")
        args.branch = pin["checkout"]["branch"]
    elif not args.branch or args.branch == pin["checkout"]["branch"]:
        raise ValueError("并行须独立分支")
    records = execution_records(feature)
    serial = check_resources(args, feature, owner, token, graph, ticket, pin, work, records)
    claimed = ticket["status"] == "claimed"
    if expanding and not claimed:
        require_verified_base(main, graph, pin, args.base)
        if serial and serial["base"] != args.base:
            raise ValueError("在途票起点与核实版本不符")
    evidence = args.evidence
    if (not evidence.startswith("evidence/") or Path(evidence).as_posix() != evidence
            or not export_materials(feature, [evidence])[evidence].strip()):
        raise ValueError("须提供基线证据")
    proof = snapshot(feature / evidence)
    allocation = [owner["startup"], key, args.worker, str(work), args.branch, args.base, evidence, proof]
    reason = "sdd-" + signature(token, "worktree", allocation)
    if claimed:
        fields = verified_claim(ticket, owner, token)
        if fields.get("allocation") != reason:
            raise ValueError("原认领不符，保留现场交主 Agent")
    elif key not in graph["ready"]:
        raise ValueError("票未就绪，核实进度")
    exists = work.exists()
    if claimed and not exists:
        raise ValueError("原工作树丢失")

    head = git(main, "rev-parse", "HEAD")
    advanced = head != args.base
    if advanced and not (serial or parallel and claimed):
        raise ValueError("起点或现场漂移")

    def check(*, publishing=False):
        if expanding and claimed and not serial and advanced:
            # Keep the signed allocation at its original base. Verify the new landing separately.
            require_verified_base(main, graph, pin, head)
            git(main, "merge-base", "--is-ancestor", args.base, head)
        if not claimed and inspect_feature(feature) != graph:
            raise ValueError("工单图变化，须重新排程")
        if (versions(feature, main) != before or prepared(owner, token, feature)[1] != pin
                or snapshot(feature / evidence) != proof
                or git(main, "rev-parse", "HEAD") != head
                or serial and git(main, "merge-base", args.base, head) != args.base
                or advanced and not serial and not expanding and not evidenced_advance(feature, main, owner, token, graph,
                                                      records, args.base, head)
                or git(main, "merge-base", pin["base"], args.base) != pin["base"]
                or not publishing and dirty(main, main, feature, evidence, records, token,
                                            serial_inflight=serial is not None)):
            raise ValueError("起点或现场漂移")
        if exists:
            source = checkout(work)
            if (source["common"] != pin["checkout"]["common"] or source["branch"] != args.branch
                    or git(work, "rev-parse", "HEAD") != (args.base if parallel else head)
                    or parallel and ((Path(source["git_dir"]) / "locked").read_text().strip() != reason
                                     or dirty(work, main, feature, evidence, records, token))):
                raise ValueError("工作树归属或提交变化，保留现场")
        elif work.exists() or not work.parent.is_dir():
            raise ValueError("无法安全建树")

    check()
    inputs = [allocation, before, checkout(work) if exists else None,
              args.until, args.returned, args.resources]
    if args.resource_version == 2:
        inputs.append({"resource_version": 2})
    if advanced:
        inputs.append(head)
    revision = approve(args, inputs)
    done = ["worktree"] if exists else []
    result = dict(ok=True, revision=revision, completed=done, next="worktree",
                  ticket_version=version, evidence=evidence)
    if not exists and args.apply:
        with locked(feature), locked(main):
            from .publish import require_complete
            require_complete(feature, locked=True)
            require_idle(feature)
            check()
            git(main, "worktree", "add", "--lock", "--reason", reason,
                "-b", args.branch, "--", str(work), args.base)
        exists = True
        check()
        done.append("worktree")
    if not exists:
        return result
    result["next"] = "claim"
    if not claimed and args.apply and args.until != "worktree":
        args.action = "single-claim" if acquiring else "claim"
        args.allocation = reason
        _, mtime, args.sha256 = before[str(path)]
        args.mtime_ns = str(mtime)
        response = dispatch(args, check=check, startup=owner["startup"] if acquiring else None)
        if not response["ok"]:
            return response
        if acquiring:
            _, actual, _, _ = inspect(args)
            if not actual or actual["startup"] != owner["startup"]:
                raise ValueError("单票占用变化")
            for target in (feature / ".sdd-owner", main / ".sdd-writer"):
                before[str(target)] = snapshot(target)
        ticket = load_ticket(feature, path)
        before[str(path)] = snapshot(path)
        if (str(before[str(path)][1]), before[str(path)][2]) != (response["mtime_ns"], response["sha256"]):
            raise ValueError("认领后外改")
        result["ticket_version"] = dict(mtime_ns=response["mtime_ns"], sha256=response["sha256"])
        claimed = True
    if not claimed:
        return result
    done.append("claim")
    result["next"] = "baseline"
    saved = ticket["claim"]["signature"] in records
    if saved or args.apply and args.until == "baseline":
        args.action = "recover" if saved else "baseline"
        if (advanced or serial) and not saved:
            # The ordinary baseline operation requires both HEADs at the ticket base.
            # Keep the original signed allocation and publish only the missing anchor.
            with locked(feature), locked(main):
                from .publish import require_complete
                require_complete(feature, locked=True)
                require_idle(feature)
                check()
                lease = feature / ".sdd-owner"
                if read_record(lease, before[str(lease)]) != owner or owner["feature"] != str(feature):
                    raise ValueError("原占用变化")
                fields = verified_claim(ticket, owner, token)
                claim = ticket["claim"]
                requirements = requirements_digest(feature, key)
                if (fields["requirements_digest"] != requirements or fields["base"] != args.base
                        or fields["worker"] != args.worker or fields.get("branch") != args.branch
                        or read_record(main / ".sdd-writer", before[str(main / ".sdd-writer")]) != owner):
                    raise ValueError("认领或占用变化")
                anchor = dict(format_version=1, issue=key, workspace=str(work), source=checkout(work),
                              integration=pin["checkout"], base=args.base, worker=args.worker,
                              requirements=requirements, documents=pin["documents"],
                              evidence=evidence, sha256=proof[2])
                if token in json.dumps(anchor):
                    raise ValueError("基线包含凭据")
                identity = claim["signature"]
                updated = dict(records)
                updated[identity] = dict(anchor, signature=signature(token, identity, anchor))
                target = feature / "execution.yaml"

                def guard():
                    # publish has staged a temporary file, which can be inside main.
                    require_idle(feature)
                    check(publishing=True)
                    if checkout(work) != anchor["source"] or requirements_digest(feature, key) != requirements:
                        raise ValueError("工作区或要求变化")

                publish(target, before[str(target)], yaml.safe_dump(updated).encode(), guard)
        else:
            execution(args, check=check)
        done.append("baseline")
        result.update(next="original_worker", worker=args.worker, workspace=str(work),
                      branch=args.branch, base=args.base, issue=key)
    return result


def progress(feature, owner, result):
    steps = result["startup"] = {}
    try:
        token = os.environ.get("SDD_TOKEN", "")
        if not token or owner["proof"] != digest(token.encode()):
            raise ValueError("须复核原协调凭据")
        prepared(owner, token, feature)
        records = execution_records(feature)
        for key, state in result["statuses"].items():
            if state not in ("claimed", "implemented"):
                continue
            ticket = load_ticket(feature, resolve_issue(feature, key))
            verified_claim(ticket, owner, token)
            step = steps[key] = dict(completed=["claim"], next="baseline")
            if ticket["claim"]["signature"] in records:
                observed = execution(SimpleNamespace(feature=feature, root=None, issue=key,
                                                     action="recover", exited_worker=None))
                step["completed"].append("baseline")
                step.update(head=observed["head"], integration=observed["integration"],
                            next="original_worker")
                if state == "implemented":
                    step["completed"].append(state)
                    step["next"] = "review_integration"
    except (ValueError, OSError) as error:
        result.update(startup={}, startup_blocker=str(error), next="manual")


def landing_review(args, data, feature, main, pin, before, result, host, authority):
    """Bind registration to the reviewed startup resources and request."""
    fields = ("commit", "expected_head", "self_check")
    allowed = {"run", "workspace", "base", *fields, "authorized", "host_confirmed",
               "revision", "mtime_ns", "sha256"}
    if data.keys() - allowed or not all(
            isinstance(data.get(k), str) and data[k].strip() for k in fields):
        raise ValueError("须提供实施提交、预期集成头与自检依据，且不能含未知字段")
    head = result["candidate"]
    inputs = ["integrate", args.issue, pin, before]
    if host is not None:
        if result["evidence"][0] != dict(head=data["commit"], integration=head):
            raise ValueError("实施头变化")
        inputs.extend([data["commit"], data["expected_head"], checkout(Path(host["trial"])),
                       str(host["trial"]), host["branch"], host["target"], host["sync"]])
    elif data["commit"] != head or data["expected_head"] != head or result["evidence"][0] != dict(
            head=head, integration=head):
        raise ValueError("串行提交与预期现场不符")
    path = resolve_issue(feature, args.issue)
    _, stamp, sha = before[str(path)]
    version = dict(mtime_ns=str(stamp), sha256=sha)
    args.authorized = data.get("authorized") is True
    args.host_confirmed = data.get("host_confirmed") is True
    args.revision = data.get("revision")
    claim = load_ticket(feature, path)["claim"]
    anchor = execution_records(feature).get(claim["signature"])
    workspace = main if host is None else host["source"]
    if not anchor or anchor.get("workspace") != str(workspace):
        raise ValueError("执行基线不符")
    evidence = feature / anchor["evidence"]
    proof = snapshot(evidence)
    if not proof or proof[2] != anchor["sha256"]:
        raise ValueError("基线证据变化")
    if authority:
        inputs.append(authority.stamp)
    revision = approve(args, [*inputs, proof, head, data["self_check"]])

    def check():
        if authority:
            authority.validate()
        if (versions(feature, main) != before or snapshot(evidence) != proof
                or document_versions(feature) != pin["documents"] or checkout(main) != pin["checkout"]):
            raise ValueError("预检后现场变化")

    check()
    if not args.apply:
        return dict(result, revision=revision, ticket_version=version)
    if (str(data.get("mtime_ns")), data.get("sha256")) != (str(stamp), sha):
        raise ValueError("须复核票版本")
    request = SimpleNamespace(action="integrate", feature=feature, root=None, issue=args.issue,
                              commit=data["commit"], expected_head=data["expected_head"],
                              self_check=data["self_check"], landing_host=host, authority=authority, **version)
    saved = dispatch(request, check=check)
    if not saved["ok"]:
        return saved
    result["completed"].append("integrated")
    return dict(result, candidate=git(main, "rev-parse", "HEAD"),
                ticket_version={k: saved[k] for k in version})


def review(args, data):
    """Writes require an explicitly installed host policy and an approved preview."""
    from .status import status
    if not isinstance(data, dict) or not all(
            isinstance(data.get(k), str) and data[k].strip() for k in ("run", "workspace", "base")):
        raise ValueError("须提供 run、workspace、base")
    args.run = data["run"]
    feature, owner, token, graph = inspect(args)
    main, pin = prepared(owner, token, feature)
    head = git(main, "rev-parse", "HEAD")
    if (Path(data["workspace"]).resolve() != main or data["base"] != head
            or git(main, "merge-base", pin["base"], head) != pin["base"]):
        raise ValueError("集成现场不符")
    report = status(Path.cwd(), explicit=feature)
    if not report["ok"]:
        return report
    blockers = []
    completed = []
    evidence = []
    if args.operation == "integrate":
        before = versions(feature, main)
        state = graph["statuses"].get(args.issue)
        if state in ("claimed", "implemented"):
            args.action, args.exited_worker = "recover", None
            observed = execution(args)
            evidence.append(dict(head=observed["head"], integration=observed["integration"]))
            completed.extend(["claim", "baseline"])
        if state in ("implemented", "integrated", "resolved"):
            completed.append("implemented")
        else:
            blockers.append("实施未交回")
        if state in ("integrated", "resolved"):
            completed.append("integrated")
    else:
        blockers.extend(key for key, state in graph["statuses"].items()
                        if state not in ("integrated", "resolved"))
        if args.operation == "verify":
            from .verify import coordinate
            return coordinate(args, data, feature, main, pin, graph, report, blockers)
        if (args.operation == "complete" and COMPLETION_POLICY is not None
                and not blockers and graph["statuses"]
                and ("candidate" in data or "integrated" in graph["statuses"].values())):
            from .completion import coordinate
            return coordinate(args, data, feature, main, pin, graph, head)
        blockers.extend(report["acceptance_errors"])
        if report["acceptance"] == "completed":
            completed.append("accepted")
        elif args.operation == "complete":
            blockers.append("验收未闭合")
    result = dict(ok=True, completed=completed, blockers=blockers, next="manual",
                  evidence=evidence, delivery=report["delivery"], candidate=head)
    if args.operation == "integrate" and state == "implemented":
        from .integration import cross_host
        path = resolve_issue(feature, args.issue)
        claim = load_ticket(feature, path)["claim"]
        serial = pin["mode"] == "serial" and claim["branch"] == pin["checkout"]["branch"]
        if not serial and pin["mode"] == "serial":
            for key in outstanding_serial(feature, owner, token, graph):
                blockers.append(f"{key} 串行票尚未核实交回")
        # Legacy inspection has no landing payload and must not consult host grants.
        if not args.apply and (blockers or data.keys() == {"run", "workspace", "base"}):
            return result
        from .landing_host import bind
        authority = bind(args.issue, claim, main, pin["checkout"]["branch"], data, before[str(path)])
        host = cross_host(args.issue, authority) if not blockers else None
        if serial and host is not None:
            raise ValueError("串行执行不可启用跨分支策略")
        if serial or host is not None:
            return landing_review(args, data, feature, main, pin, before, result, host, authority)
        if args.apply and not blockers:
            raise ValueError("缺少宿主授权，禁止推进集成分支")
    if args.apply:
        raise ValueError("当前版本未启用该阶段的组合写入，保留现场")
    return result

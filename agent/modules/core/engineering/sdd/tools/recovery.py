"""Opt-in execution anchors and read-only recovery decisions."""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess

import yaml

from .acceptance import acceptance_errors, requirements_digest
from .ownership import digest, locked, publish, read_record, signature, snapshot, verify
from .tickets import TicketLoader, inspect_feature, load_ticket
from .workspace import export_materials, resolve_feature, resolve_issue


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SDD_", "GIT_"))}
    result = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
                             "-C", root, *args], env=env, capture_output=True)
    if result.returncode:
        raise ValueError(os.fsdecode(result.stderr) or f"无法核实 Git {args}")
    return os.fsdecode(result.stdout).rstrip("\n")


def checkout(root):
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("工作区根目录不符")
    return dict(inode=root.stat().st_ino, branch=git(root, "symbolic-ref", "--short", "HEAD"),
                git_dir=git(root, "rev-parse", "--absolute-git-dir"),
                common=git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))


def signed_record(token, proof, record):
    if not isinstance(proof, str) or not isinstance(record, dict):
        return False
    fields = record.copy()
    return fields.pop("signature", None) == signature(token, proof, fields)


def verified_history(feature, records, token):
    if not records:
        return set()
    paths = {feature / "execution.yaml"}
    for proof, record in records.items():
        if not signed_record(token, proof, record):
            return set()
        name = record.get("evidence")
        if not isinstance(name, str) or not name.startswith("evidence/"):
            return set()
        try:
            content, = export_materials(feature, [name]).values()
        except (ValueError, OSError):
            return set()
        if digest(content) != record.get("sha256"):
            return set()
        paths.add(feature / name)
    return paths


def dirty(root, main, feature, evidence, records, token):
    if root != main and snapshot(root / ".sdd-writer") is not None:
        return True
    metadata = Path(git(root, "rev-parse", "--absolute-git-dir"))
    if any((metadata / name).exists() for name in
           ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge",
            "rebase-apply", "sequencer", "BISECT_START", "index.lock")):
        return True
    entries = git(root, "status", "--porcelain", "-z", "--untracked-files=all",
                  "--ignore-submodules=none").split("\0")
    allowed = {main / ".sdd-writer"}
    if feature.parent == root / ".sdd":
        for name in (".sdd-owner", "spec.md", "plan.md", evidence):
            path = feature / name
            if path.is_symlink():
                return True
            if path.is_file():
                allowed.add(path)
        allowed.update(verified_history(feature, records, token))
        graph = inspect_feature(feature)
        if graph["ok"]:
            allowed.update(resolve_issue(feature, key) for key in graph["statuses"])
    return any(entry and (not entry.startswith("?? ") or root / entry[3:] not in allowed)
               for entry in entries)


def execution(args):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    token = os.environ.get("SDD_TOKEN", "")
    lease = feature / ".sdd-owner"
    with locked(feature):
        old = snapshot(lease)
        owner = read_record(lease, old)
        if (not token or not owner or owner["proof"] != digest(token.encode())
                or owner["feature"] != str(feature)):
            raise ValueError("调度凭据无效")
        main = Path(owner["workspace"])
        with locked(main) if main != feature else nullcontext():
            writer = main / ".sdd-writer"
            current = snapshot(writer)
            if read_record(writer, current) != owner:
                raise ValueError("集成工作区归属冲突")
            path = resolve_issue(feature, args.issue)
            before = snapshot(path)
            ticket = load_ticket(feature, path)
            key = ticket["id"]
            claim = ticket.get("claim")
            if ticket["status"] not in ("claimed", "implemented") or not isinstance(claim, dict):
                raise ValueError("需要活动认领")
            claim = dict(claim)
            proof = claim.pop("signature", None)
            if (proof != signature(token, key, claim) or claim["run"] != owner["run"]
                    or claim["workspace"] != str(main)):
                raise ValueError("认领归属不符")
            requirements = requirements_digest(feature, key)
            if claim.get("requirements_digest") != requirements:
                raise ValueError("认领后需求变化，须评估影响并重新认领")

            def guard():
                verify(lease, old)
                verify(writer, current)
                verify(path, before)
                if requirements_digest(feature, key) != requirements:
                    raise ValueError("要求已变化")

            return decide(args, feature, main, token, ticket, requirements, guard)


def decide(args, feature, main, token, ticket, requirements, guard):
    claim = ticket["claim"]
    proof = claim["signature"]
    key, status = ticket["id"], ticket["status"]
    path = feature / "execution.yaml"
    old = snapshot(path)
    try:
        records = yaml.load(path.read_bytes(), Loader=TicketLoader) if old else {}
    except yaml.YAMLError as exc:
        raise ValueError("无法解析执行基线") from exc
    if not isinstance(records, dict):
        raise ValueError("执行基线格式错误")
    creating = args.action == "baseline"
    if creating:
        if proof in records or status != "claimed":
            raise ValueError("已有基线，请恢复")
        work = Path(args.workspace).resolve(strict=True)
        evidence = args.evidence
    else:
        saved = records.get(proof)
        if not signed_record(token, proof, saved):
            raise ValueError("执行基线缺失或签名不符")
        work = Path(saved["workspace"])
        evidence = saved["evidence"]
    if not evidence.startswith("evidence/"):
        raise ValueError("基线证据须位于 evidence/")
    content, = export_materials(feature, [evidence]).values()
    source, target = checkout(work), checkout(main)
    if (not content.strip() or source["common"] != target["common"]
            or source["branch"] != claim.get("branch", target["branch"])):
        raise ValueError("工作区或基线证据不符")
    base = claim["base"]
    anchor = dict(workspace=str(work), source=source, integration=target, base=base,
                  worker=claim["worker"], requirements=requirements,
                  evidence=evidence, sha256=digest(content))
    head = git(work, "rev-parse", "HEAD")
    integrated = git(main, "rev-parse", "HEAD")

    def recheck():
        guard()
        if (git(work, "rev-parse", "HEAD") != head or git(main, "rev-parse", "HEAD") != integrated
                or checkout(work) != source or checkout(main) != target
                or export_materials(feature, [evidence])[evidence] != content):
            raise ValueError("工作区或证据已变化")

    def has_changes():
        return any(dirty(root, main, feature, evidence, records, token)
                   for root in {work, main})

    if creating:
        if head != base or integrated != base or has_changes():
            raise ValueError("起点不符或存在原有修改")
        records[proof] = dict(anchor, signature=signature(token, proof, anchor))
        publish(path, old, yaml.safe_dump(records).encode(), recheck)
        return dict(ok=True, base=base)
    if saved != dict(anchor, signature=signature(token, proof, anchor)):
        raise ValueError("资源、要求或证据已变化")
    action = "hold"
    if args.exited_worker == claim["worker"]:
        if has_changes():
            action = "preserve"
        elif git(main, "merge-base", base, head) != base or git(
                main, "merge-base", base, integrated) != base:
            raise ValueError("提交不再基于认领起点")
        elif head != base:
            if git(main, "merge-base", head, integrated) != head:
                action = "integrate"
            else:
                context = json.loads(os.environ.get("SDD_ACCEPTANCE_CONTEXT", "{}"))
                valid = (isinstance(context, dict) and context.get("version") == integrated
                         and context.get("dirty") == "clean"
                         and not acceptance_errors(feature, key, context=context))
                action = "writeback" if valid else "verify"
        elif status == "claimed" and integrated == base:
            action = "reassign"
    recheck()
    verify(path, old)
    return dict(ok=True, action=action, head=head, integration=integrated,
                requirements=requirements)

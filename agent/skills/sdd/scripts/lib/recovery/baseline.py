"""Opt-in execution anchors and read-only recovery decisions."""
from contextlib import nullcontext
import json
import os
import re
from pathlib import Path
import subprocess

import yaml

from ..acceptance import acceptance_errors, requirements_digest
from ..evidence_core.requirements import check_references, evidence_record, verified_references
from ..ownership import verified_claim, digest, locked, publish, read_record, signature, snapshot, verify
from ..evidence_core.stage import compliant
from ..tickets import Snapshot, execution_records, inspect_feature, load_ticket
from ..workspace import export_materials, resolve_feature, resolve_issue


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


def checksum(value):
    try:
        return digest(json.dumps(value, sort_keys=True).encode())
    except (TypeError, RecursionError) as exc:
        raise ValueError("历史材料格式异常") from exc


def instance(owner):
    return "sealed-" + checksum(owner)


OPTIONAL_DOCUMENTS = ("design.md", "state.yaml", "plan.md")
DOCUMENTS = ("spec.md", *OPTIONAL_DOCUMENTS)


def document_versions(feature):
    # JSON-compatible values survive the signed record's YAML round trip.
    return {name: list(stamp) if (stamp := snapshot(feature / name)) else None
            for name in DOCUMENTS}


def valid_documents(documents):
    if not isinstance(documents, dict) or set(documents) != set(DOCUMENTS):
        return False
    return all(stamp is None or (
        isinstance(stamp, list) and len(stamp) == 3
        and type(stamp[0]) is int and type(stamp[1]) is int
        and isinstance(stamp[2], str) and re.fullmatch("[0-9a-f]{64}", stamp[2])
    ) for stamp in documents.values())


def baseline_refs(records, token=None):
    refs = {}
    for proof, record in records.items():
        if (not isinstance(proof, str) or not re.fullmatch("[0-9a-f]{64}", proof)
                or not isinstance(record, dict)
                or ("documents" in record and not valid_documents(record["documents"]))
                or set(record) - {"issue", "documents"} != {"format_version", "workspace", "source", "integration",
                                   "base", "worker", "requirements", "evidence", "sha256", "signature"}
                or type(record["format_version"]) is not int or record["format_version"] != 1
                or not isinstance(record["evidence"], str)
                or not isinstance(record["sha256"], str)
                or not re.fullmatch("[0-9a-f]{64}", record["sha256"])
                or (token is not None and not signed_record(token, proof, record))):
            raise ValueError("基线来源或签名不符，须人工核查")
        name = record["evidence"]
        if refs.setdefault(name, record["sha256"]) != record["sha256"]:
            raise ValueError("同名证据摘要冲突")
    return refs


def verify_closed(feature):
    records = execution_records(feature)
    # A version-only placeholder contains no execution data. Never whitelist
    # it for enhanced recovery, even though manual workflows may retain it.
    if placeholders(records):
        return
    materials(feature, records)


def placeholders(records):
    return not records or records == {"base": {"format_version": 1}}


def materials(feature, records, token=None, owner=None):
    """Checksums detect drift. Only live signatures authorize sealing."""
    live, refs = {}, {}
    for key, item in records.items():
        if isinstance(key, str) and key.startswith("abandoned-"):
            fields = item.copy()
            summary = fields.pop("checksum", None)
            if (key != "abandoned-" + checksum(fields.get("owner"))
                    or summary != checksum([key, fields])
                    or not fields.get("baselines") or not fields.get("ticket")):
                raise ValueError("异常释放记录损坏")
            anchors = baseline_refs(fields["baselines"])
            if any(fields["references"].get(k) != v for k, v in anchors.items()):
                raise ValueError("异常释放证据不完整")
            refs.update(check_references(feature, fields))
            continue
        if not isinstance(key, str) or not key.startswith("sealed-"):
            live[key] = item
            continue
        fields = item.copy()
        stamp = fields.pop("signature", None)
        summary = fields.pop("checksum", None)
        if (not re.fullmatch("sealed-[0-9a-f]{64}", key)
                or set(fields) != {"format_version", "run", "started_at", "baselines", "references"}
                or not isinstance(fields["baselines"], dict) or not fields["baselines"]
                or not isinstance(fields["references"], dict)
                or not isinstance(stamp, str) or not re.fullmatch("[0-9a-f]{64}", stamp)
                or checksum([key, fields, stamp]) != summary):
            raise ValueError("封存材料损坏，须人工核查")
        current = owner and key == instance(owner)
        if current and signature(token, key, fields) != stamp:
            raise ValueError("中断封存归属不符")
        anchors = baseline_refs(fields["baselines"], token if current else None)
        if any(fields["references"].get(k) != v for k, v in anchors.items()):
            raise ValueError("封存证据不完整")
        refs.update(check_references(feature, fields))
    if live:
        if not token or (owner and instance(owner) in records):
            raise ValueError("存在未封存或冲突的执行记录，须人工核查")
        refs.update(check_references(feature, {"references": baseline_refs(live, token)}))
    return live, refs


def ticket_refs(feature, view):
    refs = {}
    for path in view.paths.values():
        blocks = view.get(path).blocks
        if blocks:
            try:
                refs.update(check_references(feature, evidence_record(blocks)))
            except (yaml.YAMLError, RuntimeError) as exc:
                raise ValueError("无法核实工单证据") from exc
    return refs


def seal(feature, owner, token, versions, guard):
    path = feature / "execution.yaml"
    records = execution_records(feature)
    if placeholders(records):
        return guard
    key = instance(owner)
    live, _ = materials(feature, records, token, owner)
    if live or key in records:
        view = Snapshot(feature)
        if not inspect_feature(feature, snapshot=view)["ok"]:
            raise ValueError("封存时工单图异常")
        refs = ticket_refs(feature, view)
        if not live and any(records[key]["references"].get(k) != v for k, v in refs.items()):
            raise ValueError("封存后引用改变，须人工核查")
    if live:
        refs.update(baseline_refs(live, token))
        fields = dict(format_version=1, run=owner["run"], started_at=owner["started_at"],
                      baselines=live, references=refs)
        stamp = signature(token, key, fields)
        records = {k: v for k, v in records.items() if k not in live}
        records[key] = dict(fields, signature=stamp, checksum=checksum([key, fields, stamp]))

    def checked():
        guard()
        materials(feature, records, token, owner)

    if live:
        data = yaml.safe_dump(records).encode()
        if token.encode() in data:
            raise ValueError("封存材料包含凭据")
        versions[path] = publish(path, versions[path], data, checked)
    checked()
    return checked


def dirty(root, main, feature, evidence, records, token, *, serial_inflight=False):
    if root != main and snapshot(root / ".sdd-writer") is not None:
        return True
    metadata = Path(git(root, "rev-parse", "--absolute-git-dir"))
    if any((metadata / name).exists() for name in
           ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge",
            "rebase-apply", "sequencer", "BISECT_START", "index.lock")):
        return True
    # The original worker still owns source edits. Always inspect SDD metadata.
    paths = ("--", ".sdd", ".sdd-writer") if serial_inflight and root == main else ()
    entries = git(root, "status", "--porcelain", "-z", "--untracked-files=all",
                  "--ignore-submodules=none", *paths).split("\0")
    ignored = git(root, "ls-files", "--others", "--ignored", "--exclude-standard",
                  "-z", "--", ".sdd").split("\0")
    entries.extend("?? " + name for name in ignored if name)
    allowed = {main / ".sdd-writer"}
    if feature.parent == root / ".sdd":
        from .transfer import LOG, require_idle
        log = require_idle(feature)
        for event in log["history"]:
            allowed.update(feature / name for name in baseline_refs(event["retired"]))
        for name in (".sdd-owner", *DOCUMENTS, LOG, evidence):
            path = feature / name
            if path.is_symlink():
                return True
            if path.is_file():
                allowed.add(path)
    try:
        _, refs = materials(feature, {} if placeholders(records) else records, token)
    except (ValueError, OSError, RuntimeError):
        return True
    if records and feature.parent == root / ".sdd":
        allowed.add(feature / "execution.yaml")
        allowed.update(feature / name for name in refs)
    if root == main:
        view = Snapshot(feature)
        graph = inspect_feature(feature, snapshot=view)
        if not graph["ok"]:
            return True
        try:
            refs = ticket_refs(feature, view)
        except (ValueError, OSError, RuntimeError):
            return True
        if feature.parent == root / ".sdd":
            allowed.update(view.paths.values())
            allowed.update(feature / name for name in refs)
    for entry in filter(None, entries):
        if not entry.startswith("?? "):
            return True
        if root / entry[3:] not in allowed and not compliant(root, entry[3:]):
            return True
    return False


def execution(args, *, check=None):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    token = os.environ.get("SDD_TOKEN", "")
    lease = feature / ".sdd-owner"
    with locked(feature):
        from .transfer import require_idle
        require_idle(feature)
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
            claim = verified_claim(ticket, owner, token)
            requirements = requirements_digest(feature, key)
            if claim.get("requirements_digest") != requirements:
                raise ValueError("认领后需求变化，须评估影响并重新认领")

            def guard():
                verify(lease, old)
                verify(writer, current)
                verify(path, before)
                if requirements_digest(feature, key) != requirements:
                    raise ValueError("要求已变化")

            if check:
                check()
            return decide(args, feature, main, token, ticket, requirements, guard)


def decide(args, feature, main, token, ticket, requirements, guard):
    claim = ticket["claim"]
    proof = claim["signature"]
    key, status = ticket["id"], ticket["status"]
    path = feature / "execution.yaml"
    old = snapshot(path)
    records = execution_records(feature)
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
    if not evidence.startswith("evidence/") or Path(evidence).as_posix() != evidence:
        raise ValueError("基线证据须位于 evidence/")
    content, = export_materials(feature, [evidence]).values()
    source, target = checkout(work), checkout(main)
    if (not content.strip() or source["common"] != target["common"]
            or source["branch"] != claim.get("branch", target["branch"])):
        raise ValueError("工作区或基线证据不符")
    base = claim["base"]
    anchor = dict(format_version=1, workspace=str(work), source=source, integration=target, base=base,
                  worker=claim["worker"], requirements=requirements,
                  evidence=evidence, sha256=digest(content))
    if creating or "issue" in saved:
        anchor["issue"] = key
    linked = any((feature / name).is_symlink() for name in DOCUMENTS)
    documents = None if linked else document_versions(feature)
    if creating:
        if linked:
            raise ValueError("基线材料不能是符号链接")
        anchor["documents"] = documents
    elif "documents" in saved:
        anchor["documents"] = saved["documents"]
    head = git(work, "rev-parse", "HEAD")
    integrated = git(main, "rev-parse", "HEAD")

    def recheck():
        guard()
        if ((not linked and document_versions(feature) != documents)
                or git(work, "rev-parse", "HEAD") != head or git(main, "rev-parse", "HEAD") != integrated
                or checkout(work) != source or checkout(main) != target
                or export_materials(feature, [evidence])[evidence] != content):
            raise ValueError("工作区或证据已变化")

    def has_changes():
        return any(dirty(root, main, feature, evidence, records, token)
                   for root in {work, main})

    if creating:
        if head != base or integrated != base or has_changes():
            raise ValueError("起点不符或存在原有修改")
        if token in json.dumps(anchor):
            raise ValueError("基线包含凭据")
        if placeholders(records):
            records = {}
        records[proof] = dict(anchor, signature=signature(token, proof, anchor))
        publish(path, old, yaml.safe_dump(records).encode(), recheck)
        return dict(ok=True, base=base)
    drift = linked or (saved["documents"] != documents if "documents" in saved else
                       any(documents[name] for name in OPTIONAL_DOCUMENTS))
    if saved != dict(anchor, signature=signature(token, proof, anchor)):
        raise ValueError("资源、要求或证据已变化")
    action = "hold"
    if args.exited_worker == claim["worker"]:
        if drift or has_changes():
            action = "preserve"
        elif git(main, "merge-base", base, head) != base or git(
                main, "merge-base", base, integrated) != base:
            raise ValueError("提交不再基于认领起点")
        elif head != base:
            if git(main, "merge-base", head, integrated) != head:
                # Unreported local checks still require manual intake. When
                # supplied, the ticket evidence must describe this exact HEAD.
                view = Snapshot(feature)
                blocks = view.get(view.resolve(key)).blocks
                action = "integrate"
                if blocks:
                    record = evidence_record(blocks)
                    if (record.get("version") != head or record.get("dirty") != "clean"
                            or verified_references(view, key) is None):
                        action = "preserve"
            else:
                context = json.loads(os.environ.get("SDD_ACCEPTANCE_CONTEXT", "{}"))
                valid = (isinstance(context, dict) and context.get("version") == integrated
                         and context.get("dirty") == "clean"
                         and not acceptance_errors(feature, key, context=context,
                                                   final=claim.get("single", False)))
                action = "writeback" if valid else "verify"
        elif status == "claimed" and integrated == base:
            action = "reassign"
    recheck()
    verify(path, old)
    return dict(ok=True, action=action, head=head, integration=integrated,
                requirements=requirements)

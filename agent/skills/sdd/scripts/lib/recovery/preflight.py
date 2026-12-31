"""Read-only inventory for session recovery. No credentials in the report."""
from pathlib import Path

from ..acceptance import requirements_digest
from ..evidence_core.requirements import check_references
from ..ownership import graph_snapshot
from .baseline import (OPTIONAL_DOCUMENTS, baseline_refs, checkout, checksum,
                       document_versions, git, materials, placeholders, ticket_refs)
from ..tickets import Snapshot, execution_records, inspect_feature
from ..workspace import digest, read_record, resolve_feature, snapshot, verify


def inspect_checkout(root, feature, changes, main):
    writer = root / ".sdd-writer"
    if root != main and read_record(writer, snapshot(writer)) is not None:
        raise ValueError("独立实施工作树存在活动写权，须人工核查")
    identity = checkout(root)
    identity["head"] = git(root, "rev-parse", "HEAD")
    directory = Path(identity["git_dir"])
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply",
                   "rebase-merge", "sequencer", "index.lock", "BISECT_LOG"):
        if (directory / marker).exists():
            raise ValueError(f"Git 操作未结束 {marker}")
    status = git(root, "status", "--porcelain=v1", "--no-renames", "-z", "-uall")
    identity["index"] = digest(git(root, "ls-files", "-s", "-z").encode())
    ignored = git(root, "ls-files", "--others", "--ignored", "--exclude-standard",
                  "-z", "--", ".sdd")
    entries = status.split("\0")
    entries.extend("?? " + name for name in ignored.split("\0") if name)
    for entry in entries:
        if not entry:
            continue
        path = root / entry[3:]
        if entry[:2] == "??" and (path == root / ".sdd-writer" or path.is_relative_to(feature)):
            continue
        if entry[:2] in ("AA", "DD") or "U" in entry[:2] or path.resolve() != path:
            raise ValueError(f"工作区冲突 {path}")
        changes[str(path)] = [entry[:2], *(snapshot(path) or (None, None, None))]
    return identity


def inventory(feature, owner, owned, pending=None, retired=()):
    main = Path(owner["workspace"])
    if main.resolve() != main or owner["feature"] != str(feature):
        raise ValueError("工作区归属不明")
    versions = graph_snapshot(feature)
    for file in (feature / ".sdd-owner", main / ".sdd-writer"):
        versions[file] = snapshot(file)
        actual = read_record(file, versions[file])
        if actual != owner and not (pending and actual and file.name == ".sdd-writer"
                                     and list(versions[file]) in (pending["outputs"].get(str(file)),
                                                                  pending.get("split_writer"))):
            raise ValueError("占用冲突")
    view = Snapshot(feature)
    graph = inspect_feature(feature, snapshot=view)
    if not graph["ok"]:
        raise ValueError("工单图无效")
    active = {}
    changes = {}
    trees = {str(main): inspect_checkout(main, feature, changes, main)}
    for key, status in graph["statuses"].items():
        if status not in ("claimed", "implemented"):
            continue
        claim = view.get(view.resolve(key)).header["claim"]
        if (claim["run"] != owner["run"] or claim["workspace"] != str(main)
                or claim.get("requirements_digest") != requirements_digest(feature, key)
                or bool(claim.get("single")) != (owner.get("mode") == "single")):
            raise ValueError("认领归属或需求不一致")
        active[key] = claim
    records = execution_records(feature)
    live = {}
    refs = ticket_refs(feature, view)
    if not placeholders(records):
        history = {}
        for key, entry in records.items():
            (history if str(key).startswith(("sealed-", "abandoned-")) else live)[key] = entry
        _, sealed = materials(feature, history)
        refs.update(sealed)
        anchors = baseline_refs(live)
        check_references(feature, {"references": anchors})
        refs.update(anchors)
        known = {view.get(p).header.get("claim", {}).get("signature")
                 for p in view.paths.values()}
        if not set(live).issubset(known):
            raise ValueError("旧基线缺少关联认领，须人工核查")
    documents = document_versions(feature)
    for key, claim in active.items():
        entry = live.get(claim["signature"])
        root = main
        if entry:
            if "documents" in entry:
                for name, current in documents.items():
                    expected = entry["documents"][name]
                    if expected != current and (name == "spec.md" or expected is not None):
                        raise ValueError(f"基线材料已变化 {name}，保留现场")
            root = Path(entry["workspace"])
            if root.resolve() != root:
                raise ValueError("实施工作区路径异常")
            tree = inspect_checkout(root, feature, changes, main)
            trees[str(root)] = tree
            if (entry.get("issue", key) != key or entry["worker"] != claim["worker"]
                    or entry["base"] != claim["base"] or entry["requirements"] != claim["requirements_digest"]
                    or entry["source"] != checkout(root) or entry["integration"] != checkout(main)):
                raise ValueError("执行基线归属异常")
        elif claim.get("branch") and claim["branch"] != trees[str(main)]["branch"]:
            paths = git(main, "worktree", "list", "--porcelain", "-z").split("\0\0")
            matches = [Path(x.split("\0")[0][9:]) for x in paths
                       if "branch refs/heads/" + claim["branch"] in x.split("\0")]
            if len(matches) != 1:
                raise ValueError("无法定位实施分支")
            root = matches[0]
            trees[str(root)] = inspect_checkout(root, feature, changes, main)
        tree = trees[str(root)]
        if (tree["common"] != trees[str(main)]["common"] or
                claim.get("branch", tree["branch"]) != tree["branch"] or
                tree["head"] != claim["base"] or trees[str(main)]["head"] != claim["base"]):
            raise ValueError("分支或提交漂移，须人工核实")
    if pending:
        for root in pending["trees"]:
            if root not in trees:
                registered = git(main, "worktree", "list", "--porcelain", "-z").split("\0")
                if "worktree " + root not in registered:
                    raise ValueError("原工作树已变更")
                trees[root] = inspect_checkout(Path(root), feature, changes, main)
    for path in feature.rglob("*"):
        if path.is_symlink():
            raise ValueError("任务目录存在符号链接")
        if path.is_file():
            versions.setdefault(path, snapshot(path))
    if document_versions(feature) != documents:
        raise ValueError("预检期间材料已变化")
    for path, stamp in versions.items():
        verify(path, stamp)
    allowed = set(view.paths.values()) | {
        feature / name for name in (".sdd-owner", "execution.yaml", "spec.md",
                                    ".sdd-recovery.json", *refs, *retired)}
    # An unavailable credential cannot authenticate the old signature. Require
    # explicit review for each optional document, including legacy plans.
    allowed.difference_update(feature / name for name in OPTIONAL_DOCUMENTS)
    unbound = {str(p) for p in versions if p.is_relative_to(feature) and p not in allowed}
    review = set(changes) | unbound
    if not set(owned) <= review:
        raise ValueError("确认范围与实际修改不一致")
    unknown = sorted(review - set(owned))
    result = dict(ok=True, ready=not unknown, unknown=unknown, changes=changes,
                  run=owner["run"], mode=owner.get("mode"), trees=trees,
                  active=sorted(active), requirements=requirements_digest(feature), statuses=graph["statuses"], references=refs,
                  files={str(p): v for p, v in versions.items()},
                  risks="原执行者仍可直接写文件，外改即停",
                  plan="保留工作树，原地换权，重新认领并验收活动票")
    result["digest"] = checksum(result)
    return result


def preflight(args):
    feature = resolve_feature(Path.cwd(), explicit=args.feature, root=args.root)
    from .transfer import recover_session
    return recover_session(feature, args)

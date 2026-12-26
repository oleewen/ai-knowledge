"""Read-only comparison of reviewed scopes against registered local Git refs."""
from datetime import datetime
import json
from pathlib import Path
import re

from modules.knowledge.instance.identity import identity, scoped_hosts
from .application import git, inspect, require_text, snapshot


def key(source):
    return source["repo"], source["branch"], source["scope"]


def paths(repo, args, scope):
    raw = git(repo, "--literal-pathspecs", *args, "--", scope)
    return [p for p in raw.split("\0") if p and
            Path(p).suffix.lower() not in {".md", ".rst", ".adoc"} and
            not p.startswith(".application-knowledge/")]


def check(source, row, target):
    require_text(row, "entity", "symbol", "verified_at", "evidence", "progress")
    stamp = datetime.fromisoformat(row["verified_at"].replace("Z", "+00:00"))
    if not stamp.tzinfo or row["progress"] not in ("complete", "partial"):
        raise ValueError("核实时间需带时区，进度须为 complete 或 partial")
    repo, scope = source["root"], source["scope"]
    ranges = row["invalidation_scope"]
    if not isinstance(ranges, list) or not ranges:
        raise ValueError("缺少失效范围")
    for item in ranges:
        if not item or ".." in Path(item).parts or not Path(item).is_relative_to(scope):
            raise ValueError("失效范围越界")
    base = row.get("commit")
    try:
        if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", base or ""):
            raise ValueError("缺少完整提交号")
        git(repo, "merge-base", "--is-ancestor", base, source["commit"])
    except ValueError as error:
        files = paths(repo, ["ls-tree", "-r", "--name-only", "-z", target], scope)
        rebuild = [p for p in files if any(Path(p).is_relative_to(r) for r in ranges)]
        return dict(record=row, target=target, changed=None, affected=None,
                    status="无法核实", reason=str(error), rebuild=rebuild)
    changed = paths(repo, ["diff", "--no-ext-diff", "--no-renames", "--name-only",
                           "-z", base, target], scope)
    affected = [p for p in changed if any(Path(p).is_relative_to(r) for r in ranges)]
    status = "部分核实" if row["progress"] == "partial" else "已核实"
    return dict(record=row, target=target, changed=changed, affected=affected,
                status="有变更待核对" if affected else status)


def validate_entity(entity, context):
    host, separator, local = entity.rpartition("/")
    kind = local.split("-", 1)[0]
    if kind in scoped_hosts():
        identity(local, host)
        service = entity if kind == "MS" else host
        if service not in {s["id"] for s in context["services"]}:
            raise ValueError("实体归属不符")
    elif (separator or not re.fullmatch(r"[A-Z][A-Z0-9]*-[A-Za-z0-9_][A-Za-z0-9_-]*", local)
          or (kind == "APP" and entity != context["app"])):
        raise ValueError("非法全局身份")


def compare(root, app, review_path):
    report = inspect(root, app, require_scope=False)
    raw, report["review_snapshot"] = snapshot(review_path)
    review = json.loads(raw)
    if review["app"] != app:
        raise ValueError("复核 APP 不符")
    sources = {key(s): s for s in report["sources"]}
    checks = []
    report["external_reviews"] = []
    for item in review.get("external", []):
        require_text(item, "kind", "version", "environment", "scope", "evidence")
        if item["kind"] not in ("runtime", "deployment", "test", "config", "upstream"):
            raise ValueError("未知证据类型")
        report["external_reviews"].append(dict(item, status="待人工核对"))
    for row in review["records"]:
        source = sources[key(row)]
        validate_entity(row["entity"], report["context"])
        checks.append(check(source, row, source["commit"]))
    reviewed = {key(row) for row in review["records"]}
    report["unreviewed"] = []
    for identity, source in sources.items():
        if identity not in reviewed:
            files = paths(source["root"], ["ls-tree", "-r", "--name-only", "-z",
                                          source["commit"]], source["scope"])
            report["unreviewed"].append(dict(source, status="无法核实", rebuild=files))
    if "candidate" in review:
        require_text(review, "candidate")
        ref = "refs/heads/" + review["candidate"]
        git(root, "check-ref-format", ref)
        tip = git(root, "rev-parse", "--verify", ref + "^{commit}")
        previews = []
        for row in review["records"]:
            source = sources[key(row)]
            if source["root"] == str(root):
                preview = check(source, row, tip)
                if preview["changed"] is not None:
                    preview["status"] = "候选待核实"
                previews.append(preview)
        report["candidate"] = dict(branch=review["candidate"], commit=tip, checks=previews)
    return dict(report, checks=checks)

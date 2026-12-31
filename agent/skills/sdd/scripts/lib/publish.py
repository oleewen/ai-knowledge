"""将已核对的拆票草案套入共享模板。"""
import argparse
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

import yaml

from . import ownership
from .evidence import _requirements
from .acceptance import feature_status
from .stage_evidence import unique_fields
from .tickets import SOURCE_HEADING, Snapshot, inspect_feature, source_line
from .workspace import resolve_feature

MODULE = Path(__file__).resolve().parents[2]
FIELDS = {"id", "slug", "title", "type", "blocked_by", "outcome", "criteria", "verification", "snapshot"}


def render(ticket):
    if not isinstance(ticket, dict):
        raise ValueError("每张工单须为 JSON 对象")
    extra = ticket.keys() - FIELDS
    if extra:
        raise ValueError(f"工单 {ticket.get('id')} 不支持字段 {', '.join(sorted(extra))}")
    key, slug = ticket["id"], ticket["slug"]
    if not re.fullmatch(r"[0-9]+", key) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        raise ValueError("需要数字编号和小写短名")
    template = (MODULE / "assets/ticket-template.md").read_text()
    _, front, body = template.split("---", 2)
    meta = yaml.safe_load(front)
    meta.update(id=key, type=ticket["type"], blocked_by=ticket["blocked_by"])
    criteria = ticket["criteria"]
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("缺少验收条件")
    for index, value in enumerate(criteria, 1):
        if not isinstance(value, str) or not value.strip() or value.splitlines() != [value]:
            raise ValueError(f"工单 {key} 验收条件第 {index} 项须为非空单行文本，请将多项分别填入 criteria 数组")
    values = [ticket["title"], ticket["outcome"], ticket["verification"]]
    if any(not isinstance(v, str) or not v.strip() for v in values):
        raise ValueError("交付内容不能为空")
    _, outcome, acceptance, verification, evidence = body.split("\n## ")
    result = ticket["outcome"]
    if "snapshot" in ticket:
        result += f"\n\n{SOURCE_HEADING}\n\n" + source_line(ticket["snapshot"])
    sections = [(outcome, result),
                (acceptance, "\n".join("- [ ] " + c.strip() for c in criteria)),
                (verification, ticket["verification"])]
    content = "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n\n"
    content += f"# {key} {ticket['title']}\n"
    for part, value in sections:
        content += "\n## " + part.splitlines()[0] + "\n\n" + value + "\n"
    return f"{key}-{slug}.md", content + "\n## " + evidence


def status(feature, current):
    if resolve_feature(Path.cwd(), explicit=feature, root=feature.parent) != feature:
        raise ValueError("Feature 路径变化")
    graph = inspect_feature(feature, snapshot=current)
    result = feature_status(feature, graph, snapshot=current)
    if not result["ok"]:
        raise ValueError(json.dumps(result, ensure_ascii=False))
    return result


def snapshot(issues):
    if issues.is_symlink():
        raise ValueError("工单目录不能是符号链接")
    versions = ownership.graph_snapshot(issues.parent)
    for name in ("spec.md", "design.md"):
        path = issues.parent / name
        versions[path] = ownership.snapshot(path)
    return versions


def publish_new(directory, name, data, guard, on_link):
    """临时文件、排他链接和清理始终使用同一目录。链接成功后即进入待核实清单。"""
    temp = ".publish-" + secrets.token_hex(16)
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as out:
        try:
            out.write(data)
            out.flush()
            os.fsync(fd)
            info = os.fstat(fd)
            version = info.st_ino, info.st_mtime_ns, ownership.digest(data)
            guard()
            os.link(temp, name, src_dir_fd=directory, dst_dir_fd=directory,
                    follow_symlinks=False)
            on_link()
            target = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if not os.path.samestat(info, target):
                raise ValueError(f"发布文件被替换 {name}")
            return version
        finally:
            try:
                current = os.stat(temp, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                if not os.path.samestat(current, os.fstat(fd)):
                    raise ValueError(f"临时文件被替换，保留现场 {temp}")
                os.unlink(temp, dir_fd=directory)


def check_scope(data, rows, current):
    if not isinstance(rows, list):
        raise ValueError("工单须为数组")
    if isinstance(data, list):
        if any("snapshot" in row for row in rows) or (current.feature / "design.md").exists():
            raise ValueError("有设计时须提供交付单元、快照及确认范围")
        return True
    if data.keys() != {"tickets", "units", "confirmed"} or not isinstance(data["units"], dict):
        raise ValueError("设计批次须列出工单、交付单元及确认范围")
    units, confirmed = data["units"], data["confirmed"]
    if (not isinstance(confirmed, list) or len(set(confirmed)) != len(confirmed)
            or not set(confirmed) <= units.keys()):
        raise ValueError("确认范围重复或越界")
    mapping = {}
    for row in rows:
        if row["type"] != "task":
            raise ValueError("设计单元须对应实施票")
        mapping[row["snapshot"]["unit"]] = [row["id"], row["blocked_by"]]
    if len(mapping) != len(rows) or mapping != units:
        raise ValueError("交付单元、票号或依赖与发布范围不符")
    return len(confirmed) == len(units)


def verify_batch(view, rows):
    seen, shared = set(), {}
    for ticket in view.tickets.values():
        source = ticket.snapshot
        if source is None:
            continue
        unit = source["unit"]
        if unit in seen:
            raise ValueError(f"重复设计单元 {unit}")
        seen.add(unit)
        for key, value in source["shared"].items():
            identifier, version = key.split()
            if shared.setdefault(identifier, (version, value)) != (version, value):
                raise ValueError(f"共享约束冲突 {key}")
    for row in rows:
        ticket = view.get(view.resolve(row["id"]))
        deps = [ref.removeprefix(view.feature.name + "#") for ref in row["blocked_by"]]
        if ticket.snapshot != row.get("snapshot") or ticket.header["blocked_by"] != deps:
            raise ValueError("快照或依赖回读不符")


def publish_batch(feature, files, expected, rows):
    issues = feature / "issues"
    written = []
    pending = [name for name, _ in files]
    uncertain = []
    directory = None

    def guard():
        if directory is not None and not os.path.samestat(os.fstat(directory), issues.lstat()):
            raise ValueError("工单目录变化，停止发布")
        if feature.resolve() != feature or snapshot(issues) != expected:
            raise ValueError("工单外改，停止发布")

    def linked():
        uncertain.append(pending.pop(0))

    try:
        with ownership.locked(feature), ExitStack() as stack:
            guard()
            issues.mkdir(exist_ok=True)
            directory = os.open(issues, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, directory)
            for name, content in files:
                guard()
                expected[issues / name] = publish_new(directory, name, content.encode(), guard, linked)
                guard()
                written.append(uncertain.pop())
            view = Snapshot(feature)
            result = status(feature, view)
            verify_batch(view, rows)
            guard()
            return result
    except (ValueError, OSError) as error:
        raise ValueError(f"{error}；已写 {written}；待核实 {uncertain}；未写 {pending}") from error


def approval_digest(current, files):
    graph, _ = _requirements(current, None, include_evidence=False)
    payload = [str(current.feature), graph, files]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def schedule(graph, limit):
    """Unit rounds only. Keep at most 32 witnesses for tied longest paths."""
    remaining = dict(graph)
    rounds, depth, paths = [], {}, {}
    while remaining:
        ready = sorted(k for k, deps in remaining.items() if depth.keys() >= set(deps))
        if not ready:
            raise ValueError("依赖成环或引用缺失")
        batch = ready[:limit]
        rounds.append(batch)
        for key in batch:
            deps = remaining.pop(key)
            longest = max((depth[d] for d in deps), default=0)
            depth[key] = longest + 1
            paths[key] = ([[key]] if not deps else
                          [path + [key] for d in deps if depth[d] == longest
                           for path in paths[d]][:32])
    maximum = max(depth.values())
    chains = [path for k in depth if depth[k] == maximum for path in paths[k]]
    return dict(blocked_by=graph, rounds=rounds, depth=maximum,
                critical_paths=chains[:32], minutes=None)


def analyze_schedule():
    parser = argparse.ArgumentParser(description="只读排程建议，不能用于发布或判定就绪")
    parser.add_argument("--analyze-schedule", type=int, required=True, metavar="LIMIT")
    limit = parser.parse_args().analyze_schedule
    data = json.load(sys.stdin)
    graph = {ticket["id"]: ticket["blocked_by"] for ticket in data["tickets"]}
    if limit < 1 or not graph or len(graph) != len(data["tickets"]):
        raise ValueError("需要正并发上限和非空、不重复的工单")
    for key, deps in graph.items():
        if (not re.fullmatch("[0-9]+", key) or not isinstance(deps, list)
                or any(d not in graph for d in deps) or len(set(deps)) != len(deps)):
            raise ValueError("需要数字编号和有效的 blocked_by 列表")
    original = schedule(graph, limit)
    proposed = dict(graph)
    kinds = {k: dict.fromkeys(deps, "hard") for k, deps in graph.items()}
    suggestions = data.get("suggestions", [])
    if not isinstance(suggestions, list):
        raise ValueError("建议须为数组")
    for item in suggestions:
        key = item["id"]
        prep = "prepare-" + key
        changes = item["dependencies"]
        if (key not in graph or prep in proposed or not isinstance(changes, dict)
                or not changes or not changes.keys() <= kinds[key].keys()
                or not set(changes.values()) <= {"interface", "integration", "hard"}
                or set(changes.values()) == {"hard"}):
            raise ValueError("建议须针对原有依赖，且至少含一条接口或联验依赖")
        for field in ("reason", "inputs", "preparation", "verification"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(f"建议缺少 {field}")
        kinds[key].update(changes)
        proposed[prep] = [d for d in graph[key] if kinds[key][d] == "hard"]
        proposed[key] = graph[key] + [prep]
    print(json.dumps(dict(advisory_only=True, limit=limit, original=original,
                          proposed=schedule(proposed, limit), dependencies=kinds,
                          suggestions=suggestions), ensure_ascii=False))


def arguments(parser):
    parser.add_argument("feature", type=Path)
    parser.add_argument("--approved", metavar="DIGEST")


def command(args):
    try:
        return execute(args)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"草案字段错误 {exc}") from exc


def execute(args):
    if args.feature.is_symlink():
        raise ValueError("Feature 不能是符号链接")
    feature = args.feature.resolve()
    if feature.parent.name == "archive":
        raise ValueError("不能向归档目录发布")
    issues = feature / "issues"
    expected = snapshot(issues)
    current = Snapshot(feature)
    if feature.exists() or args.approved is not None:
        status(feature, current)
    data = json.load(sys.stdin, object_pairs_hook=unique_fields)
    rows = data["tickets"] if isinstance(data, dict) else data
    files = [render(t) for t in rows]
    if not files:
        raise ValueError("草案为空")
    publishable = check_scope(data, rows, current)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp).resolve() / feature.name
        target = stage / "issues"
        target.mkdir(parents=True)
        for path in expected:
            if path.parent == issues:
                (target / path.name).write_bytes(path.read_bytes())
        for name, content in files:
            with (target / name).open("x") as output:
                output.write(content)
        view = Snapshot(stage)
        status(stage, view)
        verify_batch(view, rows)
    digest = approval_digest(current, files)
    if isinstance(data, dict):
        sources = [expected[feature / name] for name in ("spec.md", "design.md")]
        hashes = [version[-1] if version else None for version in sources]
        digest = ownership.digest(json.dumps([digest, sorted(data["confirmed"]), hashes]).encode())
    if snapshot(issues) != expected:
        raise ValueError("工单外改，请重新预览")
    if args.approved is None:
        return dict(ok=True, approval=digest, files=dict(files), written=False, publishable=publishable)
    if not publishable:
        raise ValueError("交付单元尚未全部确认")
    if args.approved != digest:
        raise ValueError("批准摘要不匹配，请重新预览并确认")
    return dict(publish_batch(feature, files, expected, rows), approval=digest, written=True)

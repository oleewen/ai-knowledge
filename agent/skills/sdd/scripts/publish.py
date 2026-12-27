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

MODULE = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(MODULE))
from scripts.lib import ownership
from scripts.lib.evidence import _requirements
from scripts.lib.acceptance import feature_status
from scripts.lib.tickets import Snapshot, inspect_feature
from scripts.lib.workspace import resolve_feature

FIELDS = {"id", "slug", "title", "type", "blocked_by", "outcome", "criteria", "verification"}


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
    sections = [(outcome, ticket["outcome"]),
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
    return ownership.graph_snapshot(issues.parent)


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


def publish_batch(feature, files, expected):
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
            result = status(feature, Snapshot(feature))
            guard()
            return result
    except (ValueError, OSError) as error:
        raise ValueError(f"{error}；已写 {written}；待核实 {uncertain}；未写 {pending}") from error


def approval_digest(current, files):
    graph, _ = _requirements(current, None, include_evidence=False)
    payload = [str(current.feature), graph, files]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("feature", type=Path)
    parser.add_argument("--approved", metavar="DIGEST")
    args = parser.parse_args()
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
    files = [render(t) for t in json.load(sys.stdin)]
    if not files:
        raise ValueError("草案为空")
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
        status(stage, Snapshot(stage))
    digest = approval_digest(current, files)
    if snapshot(issues) != expected:
        raise ValueError("工单外改，请重新预览")
    if args.approved is None:
        print("approval:", digest)
        for name, content in files:
            print(name, content, sep="\n", end="")
        return
    if args.approved != digest:
        raise ValueError("批准摘要不匹配，请重新预览并确认")
    print(json.dumps(publish_batch(feature, files, expected), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as error:
        sys.exit(str(error))

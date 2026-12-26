"""将已核对的拆票草案套入共享模板。"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

MODULE = Path(__file__).resolve().parents[3] / "modules/core/engineering/sdd"


def render(ticket):
    key, slug = ticket["id"], ticket["slug"]
    if not re.fullmatch(r"[0-9]+", key) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        raise ValueError("需要数字编号和小写短名")
    template = (MODULE / "templates/ticket.md").read_text()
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


def check(feature):
    result = subprocess.run([sys.executable, "-B", str(MODULE / "scripts/sdd.py"),
                             "check", str(feature), "--root", str(feature.parent)],
                            text=True, capture_output=True)
    if result.returncode:
        raise ValueError(result.stdout or result.stderr)
    return result.stdout


def snapshot(issues):
    if issues.is_symlink():
        raise ValueError("工单目录不能是符号链接")
    state = {}
    for path in issues.glob("*.md"):
        if path.is_symlink():
            raise ValueError(f"工单路径异常 {path}")
        state[path.name] = (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).digest())
    return state


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("feature", type=Path)
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args()
    feature = args.feature.absolute()
    issues = feature / "issues"
    check(feature)
    expected = snapshot(issues)
    files = [render(t) for t in json.load(sys.stdin)]
    if not files:
        raise ValueError("草案为空")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / feature.name
        target = stage / "issues"
        target.mkdir(parents=True)
        for name in expected:
            (target / name).write_bytes((issues / name).read_bytes())
        for name, content in files:
            with (target / name).open("x") as output:
                output.write(content)
        check(stage)
    if not args.approved:
        for name, content in files:
            print(name, content, sep="\n")
        return
    issues.mkdir(exist_ok=True)
    for name, content in files:
        if snapshot(issues) != expected:
            raise ValueError("工单外改，停止发布")
        path = issues / name
        with path.open("x", encoding="utf-8") as output:
            output.write(content)
        expected[name] = (path.stat().st_mtime_ns, hashlib.sha256(content.encode()).digest())
    result = check(feature)
    if snapshot(issues) != expected:
        raise ValueError("工单外改，停止交接")
    print(result)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as error:
        sys.exit(str(error))

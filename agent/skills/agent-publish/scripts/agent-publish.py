#!/usr/bin/env python3
"""agent-publish 脚本：生成已验证组合记录与制品清单；不主动推送或发布。"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

DISTRIBUTION = Path(__file__).resolve().parents[3] / "modules/platform/distribution/src"
if str(DISTRIBUTION) not in sys.path:
    sys.path.insert(0, str(DISTRIBUTION))

try:
    from install_plan import build_install_plan, write_lock
    from release import release_plan
except ImportError:
    build_install_plan = None
    write_lock = None
    release_plan = None


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="agent-publish")
    sub = parser.add_subparsers(dest="command", required=True)
    plan_cmd = sub.add_parser("plan", help="生成已验证组合的 releases 记录")
    plan_cmd.add_argument("--record", required=True, help="已验证组合记录 JSON")
    plan_cmd.add_argument("--output", required=True, help="releases/<版本>/ 输出目录")
    inherit = sub.add_parser("inherit", help="判断精确版本与摘要是否匹配验收记录")
    inherit.add_argument("--record", required=True)
    inherit.add_argument("--resolve", required=True, help="重新求解得到的组合 JSON")
    args = parser.parse_args(argv)
    if args.command == "inherit":
        rec = json.loads(Path(args.record).read_text(encoding="utf-8"))
        resolved = json.loads(Path(args.resolve).read_text(encoding="utf-8"))
        expected = {x["name"]: (x["version"], x.get("digest") or x.get("artifact_digest")) for x in rec.get("lock", [])}
        actual = {x["name"]: (x["version"], x.get("digest") or x.get("artifact_digest")) for x in resolved.get("packages", [])}
        ok = bool(expected) and expected == actual and bool(rec.get("acceptance"))
        print("inherited" if ok else "rejected")
        return 0 if ok else 1

    record_path = Path(args.record)
    if not record_path.is_file():
        return _fail(f"缺少组合记录: {record_path}")
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return _fail(f"组合记录无法解析: {exc}")
    if not isinstance(record, dict) or not str(record.get("version") or "").strip():
        return _fail("组合记录缺少版本")
    acceptance = record.get("acceptance") if isinstance(record, dict) else None
    if not isinstance(acceptance, list) or not acceptance:
        return _fail("未提供组合验收范围，拒绝记录发布")
    lock = record.get("lock")
    if not isinstance(lock, list) or not lock:
        return _fail("缺少精确 manifest.lock")
    artifacts = record.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        return _fail("缺少制品 SHA-256")
    for entry in lock:
        name = str(entry.get("name") or "")
        digest = str(entry.get("digest") or entry.get("artifact_digest") or "")
        if not name or not digest or len(digest) != 64:
            return _fail("锁缺少精确版本或制品摘要")
        if artifacts.get(name) != digest:
            return _fail(f"制品摘要与锁不一致: {name}")
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    lines = ["packages:"]
    checks = []
    for entry in lock:
        name = str(entry["name"])
        kind = str(entry.get("kind") or "module")
        version = str(entry.get("version") or "")
        digest = str(entry.get("digest") or entry.get("artifact_digest") or "")
        lines.extend([
            f"  - kind: {kind}",
            f"    name: {name}",
            f'    version: "{version}"',
            f'    digest: "{digest}"',
        ])
        checks.append(f"{digest}  releases/{version}/{name}")
    (output / "manifest.lock").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (output / "checksums.sha256").write_text("\n".join(checks) + "\n", encoding="utf-8")
    (output / "compatibility.yaml").write_text(
        "version: 1\ncombination: " + json.dumps(record.get("combination", []), ensure_ascii=False) + "\nacceptance: " + json.dumps(acceptance, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Thin upgrade orchestration: repo packages vs third-party sources."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[3]
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))

from modules.core.development import packaging
from modules.core.foundation.common.filesystem import transaction as tx
from modules.platform.distribution.installation import managed
from modules.platform.distribution.resolution import v2


def _names(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def _digest(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _upgrade_argv(source: str, packages: dict) -> list[str]:
    """Build only the supported source-qualified, exact-version CLI action."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]*", source):
        raise ValueError("CLI 参数中的来源无效")
    argv = ["upgrade", "--source", source]
    for name, item in sorted(packages.items()):
        version = item["candidate"]
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name)
                or not isinstance(version, str)
                or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version)):
            raise ValueError("CLI 参数中的包名或候选版本无效")
        argv.append(f"{name}@{version}")
    return argv


def _external_plan(args, names, home):
    if tx.pending(home):
        raise ValueError("有未完成事务，请先核实并恢复")
    if not args.cli or not args.evidence:
        raise ValueError("须提供已核实的 CLI 与证据")
    cli = Path(args.cli).resolve(strict=True)
    evidence = json.loads(Path(args.evidence).read_bytes())
    if (not cli.is_file() or not os.access(cli, os.X_OK)
            or hashlib.sha256(cli.read_bytes()).hexdigest() != evidence["cli_sha256"]
            or evidence["source"] != args.source or evidence["store"] != str(home)
            or evidence["operation"] != "upgrade" or set(evidence["packages"]) != set(names)):
        raise ValueError("来源、目标或 CLI 能力与证据不符")
    argv = _upgrade_argv(args.source, evidence["packages"])
    if evidence.get("argv") != argv:
        raise ValueError("CLI 参数与授权来源或候选不符")
    baseline, expected = {}, {}
    for item in evidence["packages"].values():
        if (not item["installed"] or not item["candidate"]
                or item["candidate"] == item["installed"]
                or not item["baseline"] or not item["expected"]
                or baseline.keys() & item["baseline"].keys()
                or expected.keys() & item["expected"].keys()):
            raise ValueError("缺少受管基线或独立候选")
        baseline.update(item["baseline"])
        expected.update(item["expected"])
    for digest in (*baseline.values(), *expected.values()):
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("文件摘要无效")
    before = tx.snapshot(home, sorted(baseline.keys() | expected.keys()))
    protected = [name for name, info in before.items()
                 if (info or {}).get("sha256") != baseline.get(name) or info and "target" in info]
    plan = dict(source_kind="third-party", source=args.source, cli=str(cli), evidence=evidence,
                before=before, protected=protected, written=False)
    plan["approval"] = _digest(plan)
    return plan, expected, argv


def delegate_external(args, names):
    home = Path(args.store).resolve(strict=True)
    if args.action == "preview":
        return _external_plan(args, names, home)[0]
    with tx.exclusive(home):
        plan, expected, argv = _external_plan(args, names, home)
        if args.approve != plan["approval"] or plan["protected"]:
            raise ValueError("计划未批准或存在本机差异，请重新预览")
        plan.update(status="stopped", written=None, external_effects="未核实")
        try:
            result = subprocess.run([plan["cli"], *argv], cwd=home,
                                    capture_output=True, text=True, errors="replace", check=False)
            plan.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr)
            after = tx.snapshot(home, plan["before"])
            plan.update(after=after, written=after != plan["before"])
            plan["mismatches"] = [name for name, info in after.items()
                                  if (info or {}).get("sha256") != expected.get(name)
                                  or (info and "target" in info)]
            if result.returncode == 0 and not plan["mismatches"]:
                plan["status"] = "completed"
        except Exception as exc:
            plan["error"] = str(exc)
        return plan


def unpack(item):
    files = {}
    with zipfile.ZipFile(io.BytesIO(item.artifact)) as archive:
        for entry in archive.infolist():
            mode = entry.external_attr >> 16
            name = entry.filename
            path = Path(name)
            if (not path.parts or path.is_absolute() or ".." in path.parts
                    or str(path) != name.removesuffix("/") or "\\" in name
                    or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
                raise ValueError(f"非法制品路径 {name}")
            if entry.is_dir():
                continue
            if name in files or stat.S_ISDIR(mode):
                raise ValueError(f"非法制品成员 {name}")
            files[name] = tx.File(archive.read(entry), 0o755 if mode & 0o111 else 0o644)
    if files["manifest.yaml"].data != item.manifest:
        raise ValueError("制品清单失配")
    return files


def _locked(raw, lock, targets, context, pool, tools):
    roots = {(r["kind"], r["name"]): r["constraint"] for r in lock["roots"]}
    try:
        exact = v2.replay(raw, pool, **context, roots=roots, cli=tools)
    except ValueError as exc:
        raise ValueError(f"升级锁失配 {exc}") from exc
    old, new = ({(p["kind"], p["name"]): p for p in data["packages"]}
                for data in (lock, exact))
    if not targets:
        upgraded = sorted(k for k in roots if packaging.release(new[k]["version"])
                          > packaging.release(old[k]["version"]))
        if not upgraded:
            raise ValueError("锁未升级任何已装根")
        # With no selection, require joint approval for every affected root in a group.
        if len(upgraded) == 1:
            targets = upgraded
    for key in targets:
        if packaging.release(new[key]["version"]) <= packaging.release(old[key]["version"]):
            raise ValueError(f"锁未升级 {key}")
    changes = {}
    for key in sorted(old.keys() | new.keys()):
        if old.get(key) == new.get(key):
            continue
        before = old.get(key, {}).get("version")
        after = new.get(key, {}).get("version")
        if before == after and old[key]["artifact_sha256"] != new[key]["artifact_sha256"]:
            raise ValueError(f"锁中同版制品漂移 {key}")
        changes[key] = dict(before=before, after=after, reason="显式锁指定" if before != after else "显式锁换绑 CLI")
    joint = tuple(k for k in changes if k in roots and k not in targets)
    return v2.Plan(exact, changes, joint)


def _repo(args, names, official):
    home = Path(args.store)
    report = {}

    def request():
        state = managed.read(home)
        lock = state["lock"] if state else {"roots": []}
        targets = []
        for name in names:
            matches = [(r["kind"], r["name"]) for r in lock["roots"]
                       if name in (r["name"], f"{r['kind']}:{r['name']}")]
            if not matches:
                raise ValueError(f"新根 {name} 请使用 agent-install")
            if len(matches) != 1:
                raise ValueError("请指定 kind:name")
            targets.extend(matches)
        if not state:
            raise ValueError("无已装根，请使用 agent-install")
        source = args.source or lock["source"]
        if not official or source != lock["source"]:
            raise ValueError("正式源缺失或不匹配")
        context, candidates, tools = official(source)
        tools = tuple(tools)
        if any(context[k] != lock[k] for k in ("source", "platform")):
            raise ValueError("正式源或平台不匹配")
        pool = []
        for item in candidates:
            doc = unpack(item).get("SKILL.md")
            raw = doc.data if doc else None
            if item.skill_md is not None and item.skill_md != raw:
                raise ValueError("制品 SKILL.md 失配")
            pool.append(replace(item, skill_md=raw))
        evidence = ""
        if args.lock:
            raw = Path(args.lock).read_bytes()
            evidence = hashlib.sha256(raw).hexdigest()
            plan = _locked(raw, lock, targets, context, pool, tools)
        else:
            plan = v2.solve({}, pool, **context, installed=lock, upgrade=targets, cli=tools)
        report.update(source=source, snapshot=context["snapshot"], store=str(home.resolve()),
                      lock=plan.lock, changes={":".join(k): v for k, v in plan.changes.items()},
                      joint=[":".join(k) for k in plan.joint])
        if args.action == "apply" and set(_names(args.joint)) != set(report["joint"]):
            raise ValueError(f"须联合批准 {report['joint']}")
        return managed.Source(plan, pool, unpack, evidence=evidence, cli=tools, unpack_cli=managed.python_cli)

    if args.action == "preview":
        result = managed.preview(home, request)
    else:
        result = managed.apply(home, request, args.approve)
    return dict(report, source_kind="repo", approval=result.digest,
                files=sorted(result.changes), protected=result.protected,
                conflicts=sorted(result.conflicts), retire=result.retire,
                residuals=result.residuals, written=args.action == "apply")


def main(argv: list[str] | None = None, *, official=None) -> int:
    """official(source) reloads verified stable (context, candidates, CLI candidates).

    The provider pins the official index and checks release identities and digests.
    No provider means no official upgrades, including local source directories.
    """
    parser = argparse.ArgumentParser(prog="agent-upgrade")
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--source-kind", choices=("repo", "third-party"), required=True)
    parser.add_argument("--source")
    parser.add_argument("--store")
    parser.add_argument("--packages", default="")
    parser.add_argument("--approve")
    parser.add_argument("--joint", default="")
    parser.add_argument("--lock")
    parser.add_argument("--cli")
    parser.add_argument("--evidence")
    args = parser.parse_args(argv)
    names = _names(args.packages)
    try:
        if not args.store or (not args.lock and (not args.source or not names)):
            raise ValueError("须提供来源、环境与升级对象")
        if args.source_kind == "third-party":
            if args.lock or args.joint:
                raise ValueError("第三方不接受官方锁或联合授权")
            result = delegate_external(args, names)
        else:
            if args.cli or args.evidence:
                raise ValueError("官方升级不接受第三方 CLI 或证据")
            result = _repo(args, names, official)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return int(result.get("status") == "stopped")
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

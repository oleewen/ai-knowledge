"""技能入口切换的一次性迁移：预览、执行、核验、恢复。

默认停用：不在产品运行路径启用，必须显式调用本模块。
所有写入只发生在显式传入的匿名夹具根内，绝不触碰真实安装环境。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "old-layout.json"
REPO = HERE.parents[3]

if str(REPO / "agent") not in sys.path:
    sys.path.insert(0, str(REPO / "agent"))

from modules.platform.distribution.installation import (  # noqa: E402
    begin_transaction,
    commit_transaction,
    rollback_transaction,
)

STATE_PATHS = (
    "skills",
    "manifest.lock",
    "-agent-install/ownership.json",
    "platform-discovery.json",
    ".docsconfig",
)


class MigrationError(ValueError):
    """迁移计划、授权、核验或恢复失败。"""


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(root: Path) -> dict[str, str]:
    """记录受管路径的字节摘要；目录以排序后的文件相对路径+摘要编码。"""
    out: dict[str, str] = {}
    for rel in STATE_PATHS:
        path = root / rel
        if path.is_file():
            out[rel] = _digest(path)
        elif path.is_dir():
            h = hashlib.sha256()
            for child in sorted(p for p in path.rglob("*") if p.is_file()):
                h.update(child.relative_to(path).as_posix().encode() + b"\0")
                h.update(hashlib.sha256(child.read_bytes()).digest())
            out[rel] = "dir:" + h.hexdigest()
        else:
            out[rel] = "absent"
    return out


def load_fixture(path: Path = FIXTURE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _manifest(name: str, version: str) -> str:
    return (
        "kind: skill\n"
        f"name: {name}\n"
        f'version: "{version}"\n'
        "distribution:\n"
        "  include: [manifest.yaml, SKILL.md]\n"
    )


def build_anonymous_fixture(root: Path, fixture: dict) -> dict:
    """在空目录构造旧布局：26 个旧入口、旧锁、归属记录和用户配置。"""
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        raise MigrationError(f"夹具根必须为空: {root}")
    skills = root / "skills"
    skills.mkdir(parents=True, exist_ok=True)
    legacy = fixture["legacy_skills"]
    for name in legacy:
        pkg = skills / name
        pkg.mkdir(parents=True, exist_ok=True)
        (pkg / "manifest.yaml").write_text(_manifest(name, "2026.12.15.1"), encoding="utf-8")
        (pkg / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
    lock = ["packages:"]
    for name in legacy:
        lock += [
            "  - kind: skill",
            f"    name: {name}",
            '    version: "2026.12.15.1"',
            f'    digest: "{_digest(skills / name / "SKILL.md")}"',
            f'    manifest_digest: "{_digest(skills / name / "manifest.yaml")}"',
        ]
    (root / "manifest.lock").write_text("\n".join(lock) + "\n", encoding="utf-8")
    meta = root / "-agent-install"
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "ownership.json").write_text(
        json.dumps({"version": 1, "packages": [{"name": n, "kind": "skill"} for n in legacy]}, indent=2) + "\n",
        encoding="utf-8",
    )
    (root / "platform-discovery.json").write_text(
        json.dumps({"version": 1, "packages": [{"name": n} for n in legacy]}, indent=2) + "\n",
        encoding="utf-8",
    )
    (root / ".docsconfig").write_text(
        "LIBRARY_ID=fixture-lib\nKNOWLEDGE_TYPE=company\n", encoding="utf-8"
    )
    return _snapshot(root)


def preview(root: Path, fixture: dict) -> dict:
    """零写入预览：列出退役、保留与新增入口，以及锁和配置摘要。"""
    root = Path(root)
    before = _snapshot(root)
    skills = root / "skills"
    present = sorted(p.name for p in skills.iterdir()) if skills.is_dir() else []
    legacy = list(fixture["legacy_skills"])
    current = sorted(fixture["retained"] + fixture["new"])
    plan = {
        "migration": "skill-cutover",
        "writes": False,
        "remove": sorted(set(present) - set(current)),
        "retain": sorted(set(present) & set(current)),
        "add": sorted(set(current) - set(present)),
        "legacy_absent_from_source": sorted(set(legacy) - set(present)),
        "target_count": len(current),
        "before": before,
    }
    if _snapshot(root) != before:
        raise MigrationError("预览写入了目标")
    return plan


def approval_digest(plan: dict) -> str:
    """审批绑定计划结构与写前摘要，预览后目标被改动则拒绝执行。"""
    payload = {k: plan[k] for k in ("remove", "retain", "add", "target_count")}
    payload["before"] = plan["before"]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def execute(root: Path, fixture: dict, approved: str, *, inject: str | None = None, checkpoint: Path | None = None) -> dict:
    """按已批准计划执行；失败整批恢复，断点接续不重复写入。"""
    root = Path(root)
    if checkpoint is not None and checkpoint.is_file():
        done = json.loads(checkpoint.read_text(encoding="utf-8"))
        if done.get("approved") == approved and done.get("completed") and _snapshot(root) == done.get("after"):
            return {"resumed": True, "writes": False, "after": done["after"]}
    plan = preview(root, fixture)
    if approval_digest(plan) != approved:
        raise MigrationError("计划已变化或未批准，请重新预览")
    skills = root / "skills"
    backup = Path(tempfile.mkdtemp(prefix="skill-cutover-txn-"))
    paths = [
        skills,
        root / "manifest.lock",
        root / "-agent-install" / "ownership.json",
        root / "platform-discovery.json",
        root / ".docsconfig",
    ]
    begin_transaction(backup, paths)
    written: list[str] = []
    try:
        for name in plan["remove"]:
            if inject == "remove" and written:
                raise MigrationError("注入失败：移除阶段中断")
            shutil.rmtree(skills / name)
            written.append(f"-{name}")
        if inject == "remove":
            raise MigrationError("注入失败：移除阶段中断")
        for name in plan["add"]:
            pkg = skills / name
            pkg.mkdir(parents=True, exist_ok=True)
            (pkg / "manifest.yaml").write_text(_manifest(name, "2026.12.19.1"), encoding="utf-8")
            (pkg / "SKILL.md").write_text(f"# {name}\n", encoding="utf-8")
            written.append(f"+{name}")
            if inject == "add" and len([w for w in written if w.startswith("+")]) == 1:
                raise MigrationError("注入失败：新增阶段中断")
        lock = ["packages:"]
        current = sorted(fixture["retained"] + fixture["new"])
        for name in current:
            lock += [
                "  - kind: skill",
                f"    name: {name}",
                '    version: "2026.12.19.1"',
                f'    digest: "{_digest(skills / name / "SKILL.md")}"',
                f'    manifest_digest: "{_digest(skills / name / "manifest.yaml")}"',
            ]
        if inject == "lock":
            (root / "manifest.lock").write_text("packages: []\n", encoding="utf-8")
            raise MigrationError("注入失败：写锁中断")
        (root / "manifest.lock").write_text("\n".join(lock) + "\n", encoding="utf-8")
        (root / "-agent-install" / "ownership.json").write_text(
            json.dumps({"version": 1, "packages": [{"name": n, "kind": "skill"} for n in current]}, indent=2) + "\n",
            encoding="utf-8",
        )
        discovery = {
            "version": 1,
            "lock": "manifest.lock",
            "lock_sha256": _digest(root / "manifest.lock"),
            "packages": [{"name": n, "version": "2026.12.19.1"} for n in current],
        }
        (root / "platform-discovery.json").write_text(json.dumps(discovery, indent=2) + "\n", encoding="utf-8")
        if _digest(root / ".docsconfig") != plan["before"][".docsconfig"]:
            raise MigrationError("用户配置被改写")
        after = _snapshot(root)
        commit_transaction(backup)
        result = {"resumed": False, "writes": True, "written": written, "after": after}
        if checkpoint is not None:
            checkpoint.write_text(json.dumps({"approved": approved, "completed": True, "after": after}, indent=2) + "\n", encoding="utf-8")
        return result
    except Exception:
        rollback_transaction(backup)
        shutil.rmtree(backup, ignore_errors=True)
        raise


def verify(root: Path, fixture: dict) -> dict:
    """核验目标组合、旧名无别名、锁与归属一致、用户配置保留。"""
    root = Path(root)
    skills = root / "skills"
    present = sorted(p.name for p in skills.iterdir()) if skills.is_dir() else []
    expected = sorted(fixture["retained"] + fixture["new"])
    problems: list[str] = []
    for name in fixture["retired"]:
        if (skills / name).exists():
            problems.append(f"旧名仍在运行目录: {name}")
    if present != expected:
        problems.append(f"入口集合不匹配: 缺 {sorted(set(expected)-set(present))} 多 {sorted(set(present)-set(expected))}")
    lock = (root / "manifest.lock").read_text(encoding="utf-8") if (root / "manifest.lock").is_file() else ""
    for name in fixture["retired"]:
        if f"name: {name}\n" in lock:
            problems.append(f"锁仍含旧名: {name}")
    ownership = json.loads((root / "-agent-install" / "ownership.json").read_text(encoding="utf-8"))
    owned = sorted(item["name"] for item in ownership.get("packages") or [])
    if owned != expected:
        problems.append("归属记录与目标组合不一致")
    config = (root / ".docsconfig").read_text(encoding="utf-8") if (root / ".docsconfig").is_file() else ""
    if "LIBRARY_ID=fixture-lib" not in config:
        problems.append("用户配置未保留")
    discovery = json.loads((root / "platform-discovery.json").read_text(encoding="utf-8"))
    if discovery.get("lock_sha256") != _digest(root / "manifest.lock"):
        problems.append("发现入口锁摘要不一致")
    return {"ok": not problems, "problems": problems, "count": len(present)}


def restore(root: Path, backup: Path) -> dict:
    """把旧锁、旧入口与用户配置恢复到 backup 记录的状态。"""
    root = Path(root)
    rollback_transaction(backup)
    return {"restored": True, "snapshot": _snapshot(root)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preview", "rehearse"))
    parser.add_argument("--approved")
    args = parser.parse_args(argv)
    fixture = load_fixture()
    for key in ("legacy_skills", "new", "retained", "retired"):
        for name in fixture[key]:
            if not name or name in (".", "..") or Path(name).name != name:
                parser.error("非法夹具入口名")
    with tempfile.TemporaryDirectory(prefix="skill-cutover-") as temp:
        root = Path(temp) / "home"
        before = build_anonymous_fixture(root, fixture)
        plan = preview(root, fixture)
        plan["approval"] = approval_digest(plan)
        if args.action == "preview":
            print(json.dumps(plan, ensure_ascii=False, indent=2))
            return 0
        if args.approved != plan["approval"]:
            parser.error("请先预览并显式提供匹配的 --approved 摘要")
        backup = Path(temp) / "backup"
        begin_transaction(backup, [root / rel for rel in STATE_PATHS])
        applied = execute(root, fixture, args.approved)
        try:
            checked = verify(root, fixture)
        finally:
            if _snapshot(root) != applied["after"]:
                raise MigrationError("写后摘要变化，拒绝恢复")
            restored = restore(root, backup)
        report = {"preview": plan, "execute": applied, "verify": checked, "restore": restored}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if checked["ok"] and restored["snapshot"] == before else 1


if __name__ == "__main__":
    raise SystemExit(main())

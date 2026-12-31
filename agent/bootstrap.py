"""Coordinate the two public lifecycle interfaces from the source checkout."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

AGENT = Path(__file__).resolve().parent
sys.path.insert(0, str(AGENT))
from modules.core.foundation.common.filesystem import transaction as tx
from modules.knowledge.distribution import initialization as initialize
from modules.knowledge.distribution.lifecycle import read_metadata
from modules.platform.distribution.installation import managed


def arguments():
    parser = argparse.ArgumentParser(allow_abbrev=False, prog="bootstrap.sh",
                                     epilog="--components=docs|agent|both，默认 agent；仅 Agent 用 --components=agent。首次同时安装与建库用 --components=both --agents=codex")
    parser.add_argument("--components", default="agent", metavar="docs|agent|both")
    parser.add_argument("--agent-scope", default="home", choices=("home", "project"))
    parser.add_argument("--agents")
    parser.add_argument("--preview", action="store_true")
    for flag in ("--workspace", "--meta", "--doc-target", "--link-parent"):
        parser.add_argument(flag, type=lambda path: Path(path).expanduser().absolute())
    parser.add_argument("--name")
    parser.add_argument("--layer", choices=("enterprise", "business", "system", "application"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--packages")
    group.add_argument("--packages-file", type=Path)
    args = parser.parse_args()
    if args.components not in ("agent", "both", "docs"):
        parser.error("无效 --components")
    if args.components != "agent" or args.agent_scope == "project":
        if not args.doc_target or not args.doc_target.parent.is_dir():
            parser.error("请指定 --doc-target，父目录须存在")
    if args.components != "docs" and not args.agents:
        parser.error("请指定 --agents")
    if args.doc_target and (args.doc_target.name in ("", "..") or ".." in args.doc_target.parts):
        parser.error("无效 --doc-target")
    if args.link_parent and (args.components == "agent" or ".." in args.link_parent.parts):
        parser.error("无效 --link-parent")
    if args.packages_file:
        args.packages = ",".join(args.packages_file.read_text().splitlines())
    return args


def agent_stage(args, home):
    options = ["--home", str(home), "--meta", str(args.meta)]
    if args.packages is not None:
        options.extend(["--packages", args.packages])

    def invoke(action, *extra):
        command = [sys.executable, "-IB", AGENT / "skills/agent-install/scripts/install.py",
                   action, *options, *extra]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr or result.stdout)
        print(result.stdout, flush=True)
        return result.stdout

    plan = json.loads(invoke("preview"))
    requested = set(args.agents.replace("/", ",").split(","))
    planned = {Path(link).parts[0].removeprefix(".") for link in plan["links"]}
    if requested != planned:
        raise ValueError(f"安装计划的 IDE 与 --agents={args.agents} 不一致")
    if plan["conflicts"]:
        raise ValueError("Agent 目标冲突")
    if not args.preview:
        invoke("apply", "--approve", plan["approval"])
        state = managed.read(home)
        if not state or state["lock"] != plan["lock"]:
            raise ValueError("Agent 安装结果与预览组合不一致")
        return state


def verified_state(home):
    state = managed.read(home)
    if not state:
        raise ValueError("请先 agent-install，缺少已验证环境")
    expected = {prefix + name: info for prefix, files in state["files"].items()
                for name, info in files.items()}
    expected.update({path: {"target": target} for path, target in state["links"].items()})
    for path, actual in tx.snapshot(home, expected).items():
        if not actual or not expected[path].items() <= actual.items():
            raise ValueError(f"Agent 受管文件缺失或已变化: {path}")
    return state


def binding(args, home, state):
    repo = args.doc_target.parent
    info = repo.stat()
    identity = dict(home=str(home), target=str(args.doc_target), source=str(args.meta.resolve()),
                    project=[info.st_dev, info.st_ino], environment=state,
                    name=doc_name(args), layer=doc_layer(args),
                    link_parent=str(args.link_parent) if args.link_parent else None)
    return sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest().encode()


def doc_name(args):
    return args.name if args.name is not None else args.doc_target.name


def doc_layer(args):
    return args.layer if args.layer is not None else "application"


def retry_anchors(home, repo):
    return [(home, ".agents/.agent-install/bootstrap.pending"),
            (repo, ".bootstrap-docs.pending")]


def docs_stage(args, home, installed):
    repo = args.doc_target.parent
    if args.preview and args.components == "both":
        return seed(args, home, None)
    state = verified_state(home)
    if installed and installed != state:
        raise ValueError("请先 agent-install，缺少已验证环境或身份变化")
    expected = binding(args, home, state)
    # The project detects a substituted HOME. The home detects a redirected target.
    anchors = retry_anchors(home, repo)
    records = [(root, key, tx.snapshot(root, [key])) for root, key in anchors]
    pending = any(snapshot[key] for _, key, snapshot in records)
    if pending:
        for root, key, snapshot in records:
            if (not snapshot[key] or snapshot[key].get("sha256") != sha256(expected).hexdigest()):
                raise ValueError("接续身份、组合锁或目标已变化")
        if installed:
            raise ValueError("请显式重试 --components=docs")
    try:
        seed(args, home, expected)
    except Exception:
        if installed and not pending:
            for root, key, snapshot in records:
                tx.commit(root, {key: tx.File(expected, 0o600)}, snapshot)
        raise
    if pending and not args.preview:
        for root, key, snapshot in records:
            tx.commit(root, {key: None}, snapshot)


def seed(args, home, expected):
    target = args.doc_target
    if os.path.lexists(target) and not target.is_dir():
        raise ValueError("目标路径不是目录")
    name, layer = doc_name(args), doc_layer(args)
    plan = initialize.preview(target, name, layer)
    print("远端未核实：仅核对本地 Git 配置", flush=True)
    print(json.dumps(plan, ensure_ascii=False, sort_keys=True), flush=True)
    if not args.preview:
        if binding(args, home, verified_state(home)) != expected:
            raise ValueError("环境已变化")
        result = initialize.apply(target, name, layer, plan["approval"])
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
    if args.link_parent is not None:
        link_stage(args, target)


def link_stage(args, target):
    parent = args.link_parent
    try:
        read_metadata(parent)
        from modules.knowledge.federation import relationships
        plan = relationships.preview(target, parent)
        print("预览 kb-link" if args.preview else "执行 kb-link", flush=True)
        print(json.dumps(plan, ensure_ascii=False, sort_keys=True), flush=True)
        if not args.preview:
            relationships.apply(target, parent, plan["approval"])
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        raise ValueError(f"建联失败（已保留初始化）: {exc}") from exc


def run(args, home):
    installed = None
    failed = False
    for name, stage in (("agent-install", agent_stage), ("kb-init", docs_stage)):
        if args.components == "agent" and stage is docs_stage:
            continue
        if args.components == "docs" and stage is agent_stage:
            continue
        print("预览" if args.preview else "执行", name, flush=True)
        try:
            if stage is agent_stage:
                installed = agent_stage(args, home)
            else:
                docs_stage(args, home, installed)
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f"{name}: {exc}", file=sys.stderr)
            if installed:
                print("部分完成：已完成步骤已保留，请重试 --components=docs", file=sys.stderr)
            if not args.preview:
                return 1
            failed = True
    return int(failed)


def clone(destination):
    url, ref = os.environ["GIT_REPO_URL"], os.environ["GIT_REF"]
    local = Path(url).is_dir() and ref == "HEAD"
    options = ["--no-checkout"] if local else []
    if ref != "HEAD":
        options += ["--branch", ref]
    if local and destination.resolve().is_relative_to(Path(url).resolve()):
        raise ValueError("本地克隆目标不能位于来源内")
    destination.mkdir(parents=True, exist_ok=False)
    subprocess.run(["git", "clone", "--quiet", *options, "--", url, destination], check=True)
    if local:
        subprocess.run(["git", "-C", destination, "read-tree", "HEAD"], check=True)
        for item in Path(url).iterdir():
            if item.name in {".git", ".venv", ".worktrees"}:
                continue
            if item.is_dir() and not item.is_symlink():
                shutil.copytree(item, destination / item.name, symlinks=True)
            else:
                shutil.copy2(item, destination / item.name, follow_symlinks=False)


def default_workspace(home):
    if (home / managed.CONFIG).is_file():
        config = AGENT / "modules/core/foundation/scripts/lib/docsconfig.sh"
        value = subprocess.check_output(
            [os.environ.get("BOOTSTRAP_BASH", "bash"), "-ec", 'source "$1"; docsconfig_load_workspace_abs "$2" .agents',
             "bootstrap", config, home], text=True)
        return Path(value.strip())
    return home / "workspaces"


def main(args):
    home = (args.doc_target.parent if args.agent_scope == "project" else Path.home()).resolve()
    pending = args.components != "agent" and any(
        os.path.lexists(root / key) for root, key in retry_anchors(home, args.doc_target.parent))
    if args.components == "docs":
        verified_state(home)
    if pending and args.components == "both":
        print("请先显式重试 --components=docs", file=sys.stderr)
        if args.preview:
            args.meta = args.meta or (args.workspace or default_workspace(home)) / "ai-knowledge"
            run(args, home)
        return 1
    if args.meta:
        if not args.meta.is_dir():
            raise ValueError("--meta 目录不存在")
        return run(args, home)
    workspace = args.workspace or default_workspace(home)
    retained = workspace / "ai-knowledge"
    if args.components == "docs" and pending:
        args.meta = retained
        return run(args, home)
    if args.components != "agent" and os.path.lexists(retained):
        raise ValueError(f"元库目标已存在: {retained}，请用 --meta PATH 显式选择")
    with tempfile.TemporaryDirectory() as temp:
        args.meta = Path(temp) / "meta" if args.preview or args.components == "agent" else retained
        clone(args.meta)
        return run(args, home)


if __name__ == "__main__":
    try:
        sys.exit(main(arguments()))
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))

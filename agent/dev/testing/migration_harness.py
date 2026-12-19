"""迁移验收入口。使用已有隔离检出，按工作树基线补跑缺失套件。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def check_packages(root: Path, packages: list[Path]) -> list[str]:
    """对显式选择的包检查缺清单、归属和发行资源泄漏。"""
    import yaml

    issues = []
    for package in packages:
        rel = package.relative_to(root)
        manifest = package / "manifest.yaml"
        if (".." in rel.parts or not manifest.is_file() or not manifest.resolve().is_relative_to(root.resolve())
                or manifest.resolve() != root.resolve() / rel / "manifest.yaml"):
            issues.append(f"missing: {rel}/manifest.yaml")
            continue
        data = yaml.safe_load(manifest.read_text())
        includes = data.get("distribution", {}).get("include", ["."])
        for item in includes:
            path = package / item
            if (not path.exists() or not path.resolve().is_relative_to(package.resolve())
                    or ".." in Path(item).parts or Path(item).is_absolute()):
                issues.append(f"resource: {rel}/{item}")
                continue
            for resource in [path, *path.rglob("*")]:
                parts = resource.relative_to(package).parts
                if (resource.is_symlink() or set(parts).intersection(
                        {"dev", "tests", "evals", "evidence", "reports", "__pycache__", ".env"})):
                    issues.append(f"resource: {rel}/{item}")
                    break
    return issues


def snapshot(root: Path) -> str:
    """纳入跟踪文件与未忽略的新文件，软链只读链接文本。"""
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root
    )
    digest = hashlib.sha256()
    for name in sorted(filter(None, names.split(b"\0"))):
        path = root / os.fsdecode(name)
        if path.is_symlink():
            value = b"link:" + os.fsencode(os.readlink(path))
        elif path.is_file():
            value = str(path.stat().st_mode).encode() + b":" + path.read_bytes()
        else:
            value = b"missing"
        digest.update(name + b"\0" + hashlib.sha256(value).digest())
    return digest.hexdigest()


def isolated(command, cwd, log, timeout):
    """每套使用独立 HOME、空安装根和临时目录。超时结束整个进程组。"""
    with tempfile.TemporaryDirectory(prefix="migration-") as directory:
        base = Path(directory).resolve()
        env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL") if k in os.environ}
        for key in ("HOME", "TMPDIR", "INSTALL_ROOT"):
            path = base / key
            path.mkdir()
            env[key] = str(path)
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   PYTHONDONTWRITEBYTECODE="1", KNOWLEDGE_PYTHON=sys.executable,
                   TEST_PYTHON=sys.executable)
        with log.open("xb") as stream:
            proc = subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True,
                                    stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT)
            try:
                return proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                return 124


def run_round(root, names, output, timeout, previous=None):
    if not names or len(set(names)) != len(names):
        raise ValueError("套件列表为空或重复")
    if output.resolve().is_relative_to(root.resolve()):
        raise ValueError("证据目录必须位于检出目录之外")
    before = snapshot(root)
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name) for name in names):
        raise ValueError("非法套件名")
    baseline = {"sha256": before, "python": sys.version, "suites": names, "timeout": timeout}
    if previous:
        summary = previous / "round.json"
        if summary.exists() and json.loads(summary.read_text())["after"] != before:
            raise ValueError("上轮工作树发生变化，拒绝复用")
        if json.loads((previous / "baseline.json").read_text()) != baseline:
            raise ValueError("工作树或执行条件已变化，拒绝合并")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "baseline.json").write_text(json.dumps(baseline, indent=2) + "\n")
    codes = {}
    for name in names:
        record = output / f"{name}.json"
        if previous and (previous / record.name).is_file():
            old = json.loads((previous / record.name).read_text())
            old_log = previous / f"{name}.log"
            if (old["name"] == name and old_log.is_file()
                    and old["digest"] == hashlib.sha256(old_log.read_bytes()).hexdigest()):
                codes[name] = old["exit"]
                record.write_text(json.dumps(old) + "\n")
                (output / old_log.name).write_bytes(old_log.read_bytes())
                print(f"{name}: 复用 {old['exit']}", flush=True)
                continue
        log = output / f"{name}.log"
        args = ["bash", "agent/dev/testing/run.sh", "--suite", name]
        code = isolated(args, root, log, timeout)
        if code == 0 and (not log.stat().st_size or re.search(rb"(?m)^Ran 0 tests?\b", log.read_bytes())):
            code = 2
        codes[name] = code
        record.write_text(json.dumps({"name": name, "exit": code,
                                      "digest": hashlib.sha256(log.read_bytes()).hexdigest()}) + "\n")
        print(f"{name}: {code}", flush=True)
    after = snapshot(root)
    result = {"before": before, "after": after, "codes": codes}
    (output / "round.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suites", nargs="+")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--previous", type=Path, help="同基线的上轮输出目录，仅补缺项")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("超时必须为正整数")
    result = run_round(ROOT, args.suites, args.output, args.timeout, args.previous)
    return int(result["before"] != result["after"] or any(result["codes"].values()))


if __name__ == "__main__":
    sys.exit(main())

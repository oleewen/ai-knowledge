"""仅显式运行的历史回放。需要本地基线对象、Python 3.12、PyYAML、Git、Bash 5 和真实软链。

在本目录用 python -B check.py -v 检查历史现象。python -B replay.py 输出完整 JSON，
加 --compact 可重建 baseline.json。before/after 是 states 的零基下标，unchanged
还比较文件摘要。$TMP 表示隔离目录，$PREVIEW_APPROVAL 由当次预览生成。

仅验证临时 Codex HOME 的 .agents 存储和 .codex 入口。缺件由移走临时 SKILL.md
模拟，共享升级替换临时候选。未读取真实用户安装、外改或历史锁。正式源、历史制品、
平台差异及各边最早可用契约均未核实，不能据此实装。清单依赖和静态引用分别留证。
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import yaml

from inventory import inventory

BASE = "c548dc7f79934c8444b36c1dd90aa9b1a5cccc9d"
ROOT = Path(__file__).resolve().parents[5]
BASH = shutil.which("bash", path="/opt/homebrew/bin:/usr/local/bin:" + os.environ["PATH"])


def snapshot(home):
    state = {"dirs": [], "links": {}, "files": {}, "locks": {}, "roots": []}
    for path in sorted(home.rglob("*")):
        name = path.relative_to(home).as_posix()
        if path.is_symlink():
            state["links"][name] = {"target": os.readlink(path), "live": path.exists()}
        elif path.is_dir():
            state["dirs"].append(name)
        else:
            state["files"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
            if path.name.endswith(".lock"):
                state["locks"][name] = path.read_text()
            if name == ".agents/.agent-install/environment.json":
                state["roots"] = json.loads(path.read_text())["roots"]
    return state


class Fixture:
    def __init__(self, tmp):
        self.tmp = tmp
        self.repo = tmp / "source"
        self.repo.mkdir()
        self.agent = self.repo / "agent"
        self.cases = {}
        self.env = dict(PATH=f"{Path(BASH).parent}:{Path(sys.executable).parent}:{os.environ['PATH']}",
                        HOME=str(tmp), TMPDIR=str(tmp), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="file",
                        GIT_REPO_URL=str(self.repo), GIT_REF="HEAD", LANG="en_US.UTF-8",
                        AGENT_INSTALL_PYTHON=sys.executable, PYTHONDONTWRITEBYTECODE="1")
        if subprocess.run(["git", "cat-file", "-e", BASE + "^{commit}"], cwd=ROOT,
                          env=self.env, capture_output=True).returncode:
            raise RuntimeError(f"显式历史回放需要本地提交 {BASE}，未尝试联网")
        data = subprocess.check_output(
            ["git", "archive", BASE, "agent", "bootstrap.sh"], cwd=ROOT, env=self.env)
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            archive.extractall(self.repo, filter="data")
        self.run(["git", "init", "-q"])
        self.run(["git", "add", "."])
        self.run(["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                  "commit", "-qm", "baseline"])

    def run(self, args, *, check=True):
        result = subprocess.run(list(map(str, args)), cwd=self.repo, env=self.env,
                                text=True, capture_output=True, timeout=90)
        if check and result.returncode:
            raise RuntimeError(f"{args}: {result.stderr} {result.stdout[-500:]}")
        return result

    def start(self, name):
        self.home = self.tmp / name
        self.home.mkdir()
        self.env["HOME"] = str(self.home)
        self.catalog = self.agent
        self.store = self.home / ".agents"
        self.install = [BASH, self.agent / "skills/agent-install/scripts/agent-install.sh",
                        "--meta", self.repo, "--scope=s", "--agents=codex",
                        "--workspace", self.home / "ws"]

    def record(self, name, args, **inputs):
        before = snapshot(self.home)
        result = self.run(args, check=False)
        self.cases[name] = dict(inputs=inputs, argv=result.args, code=result.returncode,
                                stdout=result.stdout, stderr=result.stderr,
                                before=before, after=snapshot(self.home))

    def missing(self):
        self.start("missing")
        args = [*self.install, "--packages", "sdd"]
        self.run(args)
        (self.store / "skills/sdd/SKILL.md").rename(self.tmp / "withheld")
        self.record("missing", self.operation("install", "sdd"), withheld="skills/sdd/SKILL.md")
        self.record("shell_retry", args)

    def operation(self, action, packages):
        return [sys.executable, "-B", self.agent / f"skills/agent-{action}/scripts/{action}.py",
                "preview", "--source", self.catalog, "--store", self.store, "--packages", packages]

    def plan(self, *args):
        preview = self.run([*self.install, *args, "--dry-run"])
        return json.JSONDecoder().raw_decode((preview.stdout + preview.stderr).split("安装计划：", 1)[1])[0]

    def published_lock(self):
        self.start("release")
        plan = self.plan("--packages", "sdd")
        packages = plan["packages"]
        record = dict(version="2026.12.28.1", acceptance=["isolated fixture"], lock=packages,
                      artifacts={p["name"]: p["artifact_digest"] for p in packages})
        source = self.home / "record.json"
        source.write_text(json.dumps(record))
        output = self.home / "release"
        self.run([sys.executable, "-B", self.agent / "skills/agent-publish/scripts/agent-publish.py",
                  "plan", "--record", source, "--output", output])
        args = [*self.install, "--lock", output / "manifest.lock"]
        self.record("lock_only", args, record=record)
        self.record("named_lock", [*args, "--packages", "sdd"])
        self.apply("remove", "sdd", "dangling")

    def apply(self, action, packages, case=None):
        args = self.operation(action, packages)
        preview = json.loads(self.run(args).stdout)
        args[args.index("preview")] = "apply"
        args.extend(["--approve", preview["approval"]])
        if case:
            self.record(case, args, preview=preview)
        else:
            self.run(args)

    def root(self):
        self.start("root")
        shared = "core/foundation/common/markdown"
        self.apply("install", "sdd," + shared)
        self.apply("remove", shared, "root")

    def both(self):
        self.start("both")
        project = self.home / "project"
        project.mkdir()
        (project / "README.md").write_text("# Project")
        self.record("both", [BASH, self.repo / "bootstrap.sh", "--components=both", "--preview",
                             "--agents=codex", "--workspace", self.home, "--meta", self.repo,
                             "--doc-target", project / "docs-probe", "--packages", "sdd"])

    def shared(self):
        self.start("upgrade")
        self.catalog = self.repo / "catalog"

        def candidate(name, day):
            path = self.catalog / "modules" / name
            path.mkdir(parents=True, exist_ok=True)
            version = f"2026.12.{day}.1"
            deps = {} if name == "shared" else {"shared": f">={version},<2027.01.01.1"}
            manifest = dict(schema_version=1, kind="module", name=name, version=version,
                            dependencies=deps, distribution={"include": ["manifest.yaml"]})
            (path / "manifest.yaml").write_text(yaml.safe_dump(manifest))
            return manifest

        old = [candidate(name, 19) for name in ("a", "b", "shared")]
        self.apply("install", "a,b")
        new = [candidate(name, 20) for name in ("a", "shared")]
        args = [*self.operation("upgrade", "a"), "--source-kind", "repo"]
        self.record("shared", args, initial=old, replacements=new)
        self.record("joint", [*self.operation("upgrade", "a,shared"), "--source-kind", "repo"])

    def resolution_lock(self):
        self.start("resolution")
        result = self.run([sys.executable, "-B", "-c",
                           "import json, sys; from pathlib import Path; sys.path.insert(0, 'agent'); "
                           "from modules.platform.distribution.resolution import build_lock; "
                           "print(json.dumps(build_lock(['sdd'], Path('agent'))))"])
        lock = self.home / "resolution.lock"
        lock.write_text(result.stdout)
        self.record("resolution_lock", [*self.install, "--packages", "sdd", "--lock", lock])


def replay():
    with tempfile.TemporaryDirectory() as directory:
        fixture = Fixture(Path(directory).resolve())
        fixture.missing()
        fixture.published_lock()
        fixture.root()
        fixture.both()
        fixture.shared()
        fixture.resolution_lock()
        report = dict(base=BASE, cases=fixture.cases, inventory=inventory(fixture, ROOT, BASE, BASH))
        return json.loads(json.dumps(report).replace(str(fixture.tmp), "$TMP"))


def compact(report):
    """归档目录、软链与锁，去重相同状态。文件摘要和命令原始输出见完整回放。"""
    states = []
    cases = {}

    def state_id(snapshot):
        state = {k: v for k, v in snapshot.items() if k != "files"}
        state["file_count"] = len(snapshot["files"])
        if state not in states:
            states.append(state)
        return states.index(state)

    for name, case in report["cases"].items():
        argv = case["argv"].copy()
        argv[0] = Path(argv[0]).name
        if "--approve" in argv:
            argv[-1] = "$PREVIEW_APPROVAL"
        cases[name] = dict(argv=argv, code=case["code"], before=state_id(case["before"]),
                           after=state_id(case["after"]), unchanged=case["before"] == case["after"])
        if case["code"]:
            cases[name]["error"] = case["stderr"].splitlines()[0]
    keys = ("platform", "python", "bash", "git", "yaml", "tags", "releases", "shallow",
            "counts", "contracts", "model_consumers", "default", "platform_dirs",
            "agent_selectors", "other_edges", "public")
    return dict(base=BASE, inventory={k: report["inventory"][k] for k in keys},
                cases=cases, states=states)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compact", action="store_true", help="输出可归档的精简记录")
    args = parser.parse_args()
    report = replay()
    print(json.dumps(compact(report) if args.compact else report, ensure_ascii=False, indent=2))

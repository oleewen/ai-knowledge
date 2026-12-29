"""release 回归共用夹具。"""
from __future__ import annotations

import hashlib
import os
import json
import subprocess
import tempfile
from unittest.mock import patch
from modules.platform.distribution.publishing import stable
from modules.platform.distribution.resolution import official
from modules.platform.distribution import resolution
from pathlib import Path
from support import bash5 as _shared_bash5

REPO = Path(__file__).resolve().parents[3]
BOOTSTRAP = REPO / "bootstrap.sh"
VERSION_SH = REPO / "agent" / "modules" / "core" / "foundation" / "scripts" / "lib" / "version.sh"
SOURCE_SH = REPO / "agent/modules/knowledge/distribution/cli/lib/source.sh"
SPAN = "[1.0.0, 2.0.0)"
CONTEXT = dict(source="fixture", platform="test", snapshot="revision")


def _bash5() -> str:
    return _shared_bash5()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _manifest(name, version, dependencies=None, kind="module", contract="1.0.0"):
    return json.dumps(dict(schema=2, kind=kind, name=name, version=version, contract=contract,
                           dependencies=dependencies or {}, exports={"api": "run"},
                           distribution={"include": ["run"]}))


def candidates(root):
    return [resolution.Candidate(**CONTEXT, manifest=path.read_bytes(), artifact=b"pkg:" + path.read_bytes())
            for path in sorted(root.rglob("manifest.yaml"))]


def resolve(root, *names, **options):
    return resolution.solve({("module", name): None for name in names}, candidates(root),
                            **CONTEXT, **options)


def _snapshot(root: Path) -> dict[str, object]:
    files: dict[str, object] = {}
    dirs: list[str] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            files[rel] = ("symlink", os.readlink(path))
        elif path.is_dir():
            dirs.append(rel)
        elif path.is_file():
            files[rel] = path.read_bytes()
    return {"dirs": dirs, "files": files}

class ReleaseFixture:
    """两棵临时 Git 树。只为读取端准备合成的历史验收记录，不执行发布。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / "source"
        self.origin = self.root / "origin"
        for path in (self.repo, self.origin):
            path.mkdir()
            subprocess.run(["git", "init", "-q", path], check=True)
        self.commit(self.origin)
        env = patch.dict(os.environ, AGENT_OFFICIAL_GIT=str(self.origin))
        env.start()
        self.addCleanup(env.stop)
        self.suite = "agent/dev/test_bundle.py"
        suite = self.repo / self.suite
        suite.parent.mkdir(parents=True)
        suite.write_text("def test_bundle(): raise AssertionError('fixture only')")

    def commit(self, path):
        subprocess.run(["git", "-C", path, "add", "."], check=True)
        subprocess.run(["git", "-C", path, "-c", "user.name=Fixture", "-c", "user.email=test@example.org",
                        "commit", "--allow-empty", "-qm", "fixture"], check=True)

    def package(self, name, version, deps=None, kind="module", contract="1.0.0"):
        path = self.repo / "agent" / (kind + "s") / name
        path.mkdir(parents=True, exist_ok=True)
        data = json.loads(_manifest(name, version, deps, kind, contract))
        if kind == "skill":
            (path / "SKILL.md").write_text(f"---\nname: {name}\n---\n")
            data["distribution"]["include"].append("SKILL.md")
        (path / "manifest.yaml").write_text(json.dumps(data))
        (path / "run").write_text(name + version)
        return path

    def plan(self, root, version, *, record=False):
        index = official.Index()
        request = dict(roots={root: None}, version=version, acceptance=self.suite)
        result, payload, pool, tools = stable.plan(self.repo, request, index)
        for row in result["releases"]:
            self.assertEqual(row["digest"], _sha(payload[row["artifact"]]))
        if record:
            evidence = dict.fromkeys(("full", "integration", "architecture", "install",
                                      "combination", "baseline"), "a" * 64)
            evidence["round_id"] = "b" * 32
            for name, file in stable.batch(index, result, payload, evidence).items():
                path = self.origin / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(file.data)
            self.commit(self.origin)
        return result

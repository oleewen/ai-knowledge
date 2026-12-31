"""B41 · 隔离演练。无生产路径、发布或远程操作入口。"""
from dataclasses import asdict, dataclass
from importlib import import_module
import json
from pathlib import Path
import shutil
import tempfile

from modules.knowledge.authoring.production.build import chapters, sources
from modules.knowledge.federation import recovery
from modules.knowledge.federation.operations import atomic_bytes, fingerprint

Window = import_module("skills.kb-upgrade.scripts.federation").Window

LAYERS = ("enterprise", "business", "system", "application")
CURRENT, TARGET = "definitions-1", "definitions-2"
EXAMPLE = Path(__file__).resolve().parents[3] / "examples/ecommerce"


@dataclass(frozen=True)
class Plan:
    executor: str
    acceptor: str
    pins: tuple[tuple[str, str], ...]
    before: str
    after: str

    @property
    def digest(self):
        return chapters.digest(chapters.encode(asdict(self)))


class Rehearsal:
    def __init__(self):
        self._temp = tempfile.TemporaryDirectory(prefix="kb-rehearsal-")
        self.root = Path(self._temp.name).resolve()
        try:
            self._window = Window(self.root)
            self._pins = tuple((layer, self._seed(layer)) for layer in LAYERS)
            self._old = self._build(CURRENT)
            self._new = self._build(TARGET)
            self.failure = None
            for layer in LAYERS:
                path = self.root / layer / "index.json"
                atomic_bytes(path, self._old[layer])
                shutil.copy2(path, self.root / (layer + ".backup"))
            self._before = self._snapshot()
        except Exception:
            self.close()
            raise

    def _seed(self, layer):
        repo = self.root / layer
        shutil.copytree(EXAMPLE / layer / "knowledge", repo / "knowledge")
        sources.git(repo, "init", "-qb", "main")
        sources.git(repo, "add", "knowledge")
        sources.git(repo, "-c", "user.name=Rehearsal", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "B41 " + layer)
        return sources.pin(repo, branch="main")

    def _check_repos(self):
        for layer, pin in self._pins:
            repo = self.root / layer
            if repo.is_symlink() or (repo / ".git").is_symlink() or not (repo / ".git").is_dir():
                raise ValueError(f"UNVERIFIED 库不可达 {layer}")
            if (sources.git(repo, "symbolic-ref", "HEAD").strip() != b"refs/heads/main"
                    or sources.pin(repo, branch="main") != pin):
                raise ValueError(f"提交漂移 {layer}")
            sources.git(repo, "diff-index", "--cached", "--quiet", pin, "--")

    def _build(self, version):
        result = {}
        for layer, pin in self._pins:
            peers = [f"{self.root / name}@{rev}" for name, rev in self._pins if name != layer]
            rows, model, origin = chapters.resolve(self.root / layer, pin, peers, {}, version=version)
            result[layer] = chapters.render(rows, model, origin)["index.json"]
        return result

    def _snapshot(self):
        files = {}
        for layer in LAYERS:
            repo = self.root / layer
            if repo.is_symlink() or not repo.is_dir():
                raise ValueError(f"UNVERIFIED 库不可达 {layer}")
            for directory, dirs, names in repo.walk():
                if directory == repo:
                    dirs.remove(".git")
                for name in names:
                    path = directory / name
                    files[str(path.relative_to(self.root))] = dict(
                        fingerprint(path), mtime=path.lstat().st_mtime_ns)
        return files

    def access(self, *, write=False):
        return self._window.access(write=write)

    def close(self):
        self._temp.cleanup()

    @property
    def paused(self):
        return self._window.pending.exists()

    def plan(self, *, executor, acceptor):
        if not executor.strip() or not acceptor.strip():
            raise ValueError("须明确执行人和验收人")
        return Plan(executor, acceptor, self._pins, chapters.digest(chapters.encode(self._before)),
                    chapters.digest(chapters.encode({k: chapters.digest(v) for k, v in self._new.items()})))

    def _verify(self, version, expected):
        self._check_repos()
        if self._snapshot() != expected:
            raise ValueError("文件外改")
        graph = {}
        for layer, pin in self._pins:
            data = json.loads((self.root / layer / "index.json").read_bytes())
            if data["model"] != version or data["commit"] != pin or data["validation"] != "full":
                raise ValueError("版本基线不符")
            rows = data["entities"]
            baseline = json.loads(self._old[layer])["entities"]
            if (not rows or graph.keys() & rows.keys() or rows.keys() != baseline.keys()
                    or any(row["layer"] != layer for row in rows.values())):
                raise ValueError("身份不明")
            graph.update(rows)
        for key, row in graph.items():
            for verb, target in row["edges"]:
                if target not in graph or [verb, key] not in graph[target]["incoming"]:
                    raise ValueError(f"引用无法反查 {key} {verb} {target}")

    def _finish(self, plan, version, expected, accept):
        self._verify(version, expected)
        if accept(version) != {"acceptor": plan.acceptor, "checks": "PASS", "identity": "PASS"}:
            raise ValueError("验收未通过")
        self._verify(version, expected)
        pending = self._window.pending
        if not pending.is_symlink() and not pending.exists():
            with pending.open("x") as record:
                record.write("UNVERIFIED")
        if pending.is_symlink() or pending.read_bytes() != plan.digest.encode():
            raise ValueError("暂停记录缺失或外改")
        pending.rename(self.root / version)
        return version

    def _restore(self, plan, accept):
        self._check_repos()
        for name, after in reversed(self._written.items()):
            layer = name.split("/")[0]
            path = self.root / name
            backup = self.root / (layer + ".backup")
            before = self._before[name]
            if self._snapshot().get(name) == before:
                continue
            if (dict(fingerprint(backup), mtime=backup.lstat().st_mtime_ns) != before
                    or self._snapshot().get(name) != after):
                continue  # 外改或备份失效，保留冲突，最终复验禁止开放。
            recovery.rollback(backup, path, authorized=True,
                              expected={k: v for k, v in after.items() if k != "mtime"})
        return self._finish(plan, CURRENT, self._before, accept)

    def cutover(self, plan, approval, accept, *, progress=None):
        if approval != plan.digest or plan != self.plan(executor=plan.executor, acceptor=plan.acceptor):
            raise ValueError("迁移及恢复计划未批准")
        with self.access(write=True):
            self._verify(CURRENT, self._before)
            with self._window.pending.open("x") as record:
                record.write(approval)
            self._written = {}
            self.failure = None
            try:
                expected = self._before.copy()
                for layer in LAYERS:
                    name = f"{layer}/index.json"
                    if self._snapshot() != expected:
                        raise ValueError("文件外改")
                    atomic_bytes(self.root / name, self._new[layer])
                    expected[name] = dict(kind="file", mode=0o644, sha256=chapters.digest(self._new[layer]),
                                          mtime=(self.root / name).stat().st_mtime_ns)
                    self._written[name] = expected[name]
                    if progress:
                        progress(layer)
                return self._finish(plan, TARGET, expected, accept)
            except (OSError, ValueError, RuntimeError) as exc:
                self.failure = str(exc)
                return self._restore(plan, accept)

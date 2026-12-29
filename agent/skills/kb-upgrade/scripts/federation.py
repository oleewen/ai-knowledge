"""Development-only, single-host maintenance window for isolated Git copies."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from modules.knowledge.authoring.production.build import chapters, sources
from modules.knowledge.distribution import upgrade
from modules.knowledge.distribution.library import check_worktree, config
from modules.knowledge.distribution.publishing import LAYERS, library_approval_digest as digest


def git(repo, *args):
    return sources.git(repo, *args).decode().strip()


def tree(repo, pin):
    files = {}
    for row in sources.git(repo, "ls-tree", "-rz", pin).split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            mode, kind, oid = meta.decode().split()
            if mode != "100644" or kind != "blob":
                raise ValueError("演练仅接受普通文件")
            files[name.decode()] = oid
    return files


def blob(data):
    # Disposable repositories use Git's default SHA-1 object format.
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def _fail(error):
    raise error


def inspect(repo, choices, config_mode=0o644):
    """Match disk (including ignored additions), index and branch independently."""
    metadata = repo / ".git"
    for name in ("index.lock", "HEAD.lock", "refs/heads/main.lock", "MERGE_HEAD", "rebase-merge", "rebase-apply"):
        if os.path.lexists(metadata / name):
            raise ValueError(f"仓库操作未完成: {repo}")
    if (repo.is_symlink() or (repo / ".git").is_symlink() or not (repo / ".git").is_dir()
            or sources.common_dir(repo).resolve() != metadata
            or Path(git(repo, "rev-parse", "--show-toplevel")).resolve() != repo
            or git(repo, "symbolic-ref", "HEAD") != "refs/heads/main"):
        raise ValueError(f"非隔离正式分支: {repo}")
    head = git(repo, "rev-parse", "HEAD")
    if head not in choices:
        raise ValueError(f"分支外改: {repo}")
    actual = {}
    for directory, dirs, files in repo.walk(on_error=_fail):
        if directory == repo:
            dirs.remove(".git")
        for name in dirs + files:
            path = directory / name
            if path.is_symlink():
                raise ValueError(f"链接: {path}")
            if name in files:
                relative = path.relative_to(repo)
                expected = config_mode if relative == Path(".docsconfig") or relative.parts[0] == "derived" else 0o644
                if not path.is_file() or path.stat().st_mode & 0o7777 != expected:
                    raise ValueError(f"非常规文件: {path}")
                data = path.read_bytes()
                actual[str(relative)] = blob(data)
    for pin in choices:
        if actual == tree(repo, pin):
            git(repo, "diff-index", "--cached", "--quiet", pin, "--")
            return head, pin
    raise ValueError(f"文件外改或新增路径冲突: {repo}")


def rebuild(root, rows):
    docs = {root / row["layer"] / "docs": row["pin"] for row in rows}
    for row in rows:
        repo = root / row["layer"]
        doc = repo / "docs"
        upstream = [f"{path}@{pin}" for path, pin in docs.items() if path != doc]
        entities, schema, origin = chapters.resolve(doc, row["pin"], upstream, {})
        model = row["model"]
        if (not entities or digest(schema) != model["sha256"]
                or any(e["layer"] != row["layer"] or any(
                    b["status"] not in {"已提取", "满足"} for b in e["evidence"]) for e in entities.values())):
            raise ValueError("主定义归属或模型依据不符")
        files = {"derived/" + k: v for k, v in chapters.render(entities, schema, origin).items()}
        cfg = sources.git(repo, "show", row["pin"] + ":.docsconfig")
        for key, field in (("VERSION", "target"), ("COMMIT", "commit"), ("SHA256", "sha256")):
            cfg, count = re.subn(rb"(?m)^(MODEL_" + key.encode() + rb"=)\S+",
                                 lambda m: m[1] + model[field].encode(), cfg)
            if count != 1:
                raise ValueError("缺少明确模型基线")
        files[".docsconfig"] = cfg
        yield files


def prepare(repo, pin, files, index):
    """Create a child commit without touching the formal index, files or ref."""
    def run(*args, data=None):
        return subprocess.check_output(
            ["git", "-C", repo, "-c", "user.name=Rehearsal", "-c", "user.email=test@example.invalid", *args],
            input=data, env=dict(os.environ, GIT_INDEX_FILE=str(index))).strip()

    run("read-tree", pin)
    entries = []
    for name, data in files.items():
        oid = run("hash-object", "-w", "--stdin", data=data)
        entries.append(b"100644 " + oid + b"\t" + name.encode() + b"\0")
    run("update-index", "-z", "--index-info", data=b"".join(entries))
    return run("commit-tree", run("write-tree"), "-p", pin, "-m", "kb-upgrade rehearsal").decode()


class Window:
    def __init__(self, root):
        self.root = Path(root)
        if any(k in os.environ for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                                        "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES")):
            raise ValueError("拒绝外部 Git 路径")
        if (self.root.parent != Path(tempfile.gettempdir()).resolve()
                or not self.root.name.startswith("kb-rehearsal-") or self.root.is_symlink()):
            raise ValueError("仅限临时演练目录")
        self.pending = self.root / "paused"

    def access(self, *, write=False):
        return self._lock(write, False)

    @contextmanager
    def _lock(self, write, recovery):
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            mode = fcntl.LOCK_EX if write else fcntl.LOCK_SH
            fcntl.flock(fd, mode | fcntl.LOCK_NB)
            if os.path.lexists(self.pending) != recovery:
                raise BlockingIOError("维护状态不符")
            yield fd
        finally:
            os.close(fd)

    def preview(self, target):
        with self.access():
            return self._plan(target)[0]

    def _plan(self, target):
        source = self.root / "source"
        inspect(source, [target])
        rows = []
        for layer in reversed(LAYERS):
            repo = self.root / layer
            pin = sources.pin(repo, branch="main")
            config_mode = (repo / ".docsconfig").lstat().st_mode & 0o7777
            if config_mode not in (0o600, 0o644):
                raise ValueError(f"配置权限异常: {repo}")
            inspect(repo, [pin], config_mode)
            cfg = config(repo)
            row = upgrade.preview_library_upgrade(repo, source=source, version=cfg["BASELINE_VERSION"],
                                                  mode="incremental", model_commit=target)
            model = row["model"]
            if (row["route"] != "federation" or model["sha256"] != model["tool_sha256"]
                    or row["changes"] or row["conflicts"] or "review_required" in row
                    or row["baseline_commit"] != row["commit"] or row["layer"] != layer
                    or row["identity"] != layer or row["doc"] != "docs" or (repo / "derived").exists()):
                raise ValueError("仅演练已核实的纯模型联邦升级")
            rows.append(dict(row, pin=pin, branch="main", config_mode=config_mode))
        candidates = list(rebuild(self.root, rows))
        for row, files in zip(rows, candidates):
            check_worktree(self.root / row["layer"], files)
            row["outputs"] = {k: chapters.digest(v) for k, v in files.items()}
        return dict(target=target, libraries=rows), candidates

    @staticmethod
    def _authorize(plan, approve, review):
        if (approve != digest(dict(plan=plan, review=review)) or review.get("digest") != digest(plan)
                or review.get("verdict") != "pass" or not review.get("reviewer", "").strip()
                or review.get("unresolved") != []):
            raise ValueError("计划未批准或复核未决")

    def apply(self, plan, *, approve, review, progress=None):
        self._authorize(plan, approve, review)
        with self.access(write=True) as directory:
            current, candidates = self._plan(plan["target"])
            if current != plan:
                raise ValueError("计划已变化")
            commits = {}
            with tempfile.TemporaryDirectory(dir=self.root) as stage:
                for row, files in zip(current["libraries"], candidates):
                    layer = row["layer"]
                    commits[layer] = prepare(self.root / layer, row["pin"], files, Path(stage) / layer)
            record = dict(plan=current, commits=commits)
            with tempfile.NamedTemporaryFile(mode="w", dir=self.root, prefix=".paused-") as stream:
                json.dump(record, stream)
                stream.flush()
                os.fsync(stream.fileno())
                # Publish the complete inode only if no other pause record appeared.
                os.link(stream.name, self.pending)
            os.fsync(directory)
            states = self._verify(record, candidates, "before")
            for row in current["libraries"]:
                layer = row["layer"]
                self._move(record, states, row, commits[layer], progress)
            self._verify(record, list(rebuild(self.root, current["libraries"])), "after")
            self._finish(record, "accepted")

    def _verify(self, record, candidates, phase):
        plan = record["plan"]
        inspect(self.root / "source", [plan["target"]])
        states = {}
        for row, files in zip(plan["libraries"], candidates, strict=True):
            layer, old = row["layer"], row["pin"]
            new = record["commits"][layer]
            repo = self.root / layer
            sources.pin(repo, new)
            expected = tree(repo, old)
            if (git(repo, "show", "-s", "--format=%P", new) != old
                    or row["outputs"] != {k: chapters.digest(v) for k, v in files.items()}
                    or (expected.keys() & files.keys()) != {".docsconfig"}):
                raise ValueError("恢复依据或新增清单不符")
            expected.update({k: blob(v) for k, v in files.items()})
            if tree(repo, new) != expected:
                raise ValueError("候选含未批准差异")
            choices = {"before": [old], "after": [new], "recover": [old, new]}
            states[layer] = inspect(repo, choices[phase], row.get("config_mode", 0o644))
        return states

    def _check_record(self, record):
        if self.pending.is_symlink() or json.loads(self.pending.read_bytes(), object_pairs_hook=sources.unique) != record:
            raise ValueError("暂停记录外改")

    def _finish(self, record, status):
        self._check_record(record)
        archive = self.root / (status + "-" + digest(record))
        if os.path.lexists(archive):
            raise ValueError("批次记录已存在")
        self.pending.rename(archive)

    def rollback(self, *, approve, review, progress=None):
        with self._lock(True, True):
            if self.pending.is_symlink():
                raise ValueError("暂停记录链接")
            record = json.loads(self.pending.read_bytes(), object_pairs_hook=sources.unique)
            plan = record["plan"]
            self._authorize(plan, approve, review)
            rows = plan["libraries"]
            if ([r["layer"] for r in rows] != list(reversed(LAYERS))
                    or any(r["library"] != str(self.root / r["layer"]) for r in rows)):
                raise ValueError("恢复清单与本次演练不符")
            candidates = list(rebuild(self.root, rows))
            states = self._verify(record, candidates, "recover")
            for row in reversed(rows):
                layer, old = row["layer"], row["pin"]
                head, disk = states[layer]
                if (head, disk) != (old, old):
                    self._move(record, states, row, old, progress)
            self._verify(record, candidates, "before")
            self._finish(record, "restored")

    def _check_batch(self, record, states):
        self._check_record(record)
        inspect(self.root / "source", [record["plan"]["target"]])
        for row in record["plan"]["libraries"]:
            layer = row["layer"]
            expected = states[layer]
            if inspect(self.root / layer, set(expected), row.get("config_mode", 0o644)) != expected:
                raise ValueError("切换前状态已变化")

    def _move(self, record, states, row, target, progress):
        layer = row["layer"]
        config_mode = row.get("config_mode", 0o644)
        # A process may stop after read-tree but before the ref compare-and-swap.
        repo = self.root / layer
        head, disk = states[layer]
        self._check_batch(record, states)
        if disk != target:
            # A restored external edit can leave Git's cached stat data stale.
            git(repo, "update-index", "--refresh")
            # Git records no read bits. Restrict the child from creation, including
            # new derived files, so a crash never exposes a private config.
            subprocess.run(["git", "--no-replace-objects", "-C", repo, "-c", "core.sharedRepository=false",
                            "read-tree", "-u", "-m", disk, target],
                           umask=0o077 if config_mode == 0o600 else 0o022, check=True)
            states[layer] = head, target
            if progress:
                progress(layer, "indexed")
            self._check_batch(record, states)
        if head != target:
            git(repo, "update-ref", "refs/heads/main", target, head)
        states[layer] = inspect(repo, [target], config_mode)
        if progress:
            progress(layer, "verified")

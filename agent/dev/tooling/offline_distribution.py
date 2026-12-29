"""Offline only. Each rehearsal owns a new private directory. Resolve home per operation."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from modules.core.development import packaging
from modules.core.foundation.common.filesystem import transaction as tx
from modules.platform.distribution.installation import managed, official
from modules.platform.distribution.installation.source_install import Install, PUBLIC_MODULES


def inventory(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"无效副本 {root}")
    paths = [str(p.relative_to(root)) for p in root.rglob("*")]
    dirs = {p: {"mode": (root / p).stat().st_mode} for p in paths
            if not (root / p).is_symlink() and (root / p).is_dir()}
    return dirs | tx.snapshot(root, set(paths) - dirs.keys())


def require(ok, detail):
    if not ok:
        raise ValueError(f"离线核验失败: {detail}")


def verify_paths(known, stamps):
    known = set(known)
    known.update(str(p) for name in tuple(known) for p in Path(name).parents if p.parts)
    require(known == stamps.keys(), sorted(known ^ stamps.keys()))


def verify_candidate(changes, stamps):
    verify_paths(changes, stamps)
    for name, item in changes.items():
        stamp = stamps[name]
        if isinstance(item, tx.Link):
            require(stamp.get("target") == item.target, name)
        else:
            require(stamp.get("sha256") == sha256(item.data).hexdigest()
                    and stamp.get("mode") == item.mode, name)


def legacy_roots(home, stamps, receipts, archive, default):
    """Check the four independent shell records and reconstruct runtime digests."""
    def read(name):
        require("sha256" in stamps.get(name, {}), name)
        return packaging.parse_manifest((home / name).read_bytes())

    state = read(managed.STATE)
    require(isinstance(state, dict) and state.get("version") == 1, managed.STATE)
    roots = state.get("roots")
    require(roots and roots == sorted(set(roots)), "旧根")
    known = {managed.STATE, managed.LOCK, managed.CONFIG, *managed.LEGACY}
    require("sha256" in stamps.get(managed.CONFIG, {}), managed.CONFIG)
    frozen = {}
    owners, locked, discovered, kinds = [], [], [], {}
    bindings, dependencies = {}, {}
    for row in state["packages"]:
        kind, name = packaging.identity(row["kind"], row["name"])
        rel = f"{kind}s/{name}"
        require(name not in kinds and row["target"] == row["store_path"] == rel
                and row["source"] == str(archive / rel), f"历史来源 {name}")
        kinds[name] = kind
        prefix = ".agents/" + rel + "/"
        files = row["files"]
        manifest = read(prefix + "manifest.yaml")
        require(all(manifest[k] == row[k] for k in ("kind", "name", "version"))
                and files.get("manifest.yaml") == row["manifest_digest"], name)
        dependencies[name] = manifest.get("dependencies", {})
        digest = sha256(b"package\0" + row["manifest_digest"].encode())
        for path in sorted(files, key=Path):
            full = prefix + path
            require(stamps.get(full, {}).get("sha256") == files[path] and full not in known, full)
            known.add(full)
            digest.update(b"\0" + path.encode() + b"\0" + bytes.fromhex(files[path]))
        history = tx.snapshot(archive, [rel + "/" + path for path in files])
        frozen.update(history)
        for path, stamp in history.items():
            require(stamp and stamp.get("sha256") == stamps[".agents/" + path]["sha256"],
                    f"历史制品 {path}")
        require(digest.hexdigest() == row["artifact_digest"], name)
        if kind == "skill":
            require("SKILL.md" in files, name)
            lines = (home / prefix / "SKILL.md").read_text().splitlines()
            require(lines and lines[0] == "---", name)
            meta = packaging.parse_manifest("\n".join(lines[1:lines.index("---", 1)]))
            tools = meta.get("cli", [])
            require(isinstance(tools, list), name)
            for tool in tools:
                packaging.identity("skill", tool)
                bindings.setdefault(name, set()).add(tool)
        owners.append({k: row[k] for k in ("kind", "name", "version", "target", "source",
                                          "manifest_digest", "artifact_digest")})
        locked.append(dict(kind=kind, name=name, version=row["version"],
                           digest=digest.hexdigest(), manifest_digest=row["manifest_digest"]))
        discovered.append(dict(name=name, version=row["version"], artifact_digest=digest.hexdigest()))
        link = "modules" if kind == "module" else rel
        entry = ".codex/" + link
        require(stamps.get(entry, {}).get("target") == str(home / ".agents" / link), entry)
        known.add(entry)
    pending, reached = list(roots), set()
    while pending:
        name = pending.pop()
        require(name in kinds, f"旧根或依赖缺失 {name}")
        if name not in reached:
            reached.add(name)
            pending.extend(dependencies[name])
    require(reached == kinds.keys(), f"旧根无法解释 {sorted(kinds.keys() - reached)}")
    require(read(managed.LOCK) == dict(packages=locked), managed.LOCK)
    require(read(managed.LEGACY[0]) == dict(version=1, packages=owners), "归属")
    require(read(managed.LEGACY[1]) == dict(version=1, packages=discovered, agents=["codex"],
            lock="manifest.lock", lock_sha256=stamps[managed.LOCK]["sha256"]), "发现记录")
    require(set(receipts) == set().union(*bindings.values()), "旧 CLI 归属")
    for tool, files in receipts.items():
        require("bin/" + tool in files, tool)
        for rel, digest in files.items():
            path = ".codex/cli/" + tool + "/" + rel
            require(stamps.get(path, {}).get("sha256") == digest, path)
            known.add(path)
    if default:
        # c548dc7f installs this unmanifested file only for DEFAULT_PLAN.
        route = "skills/routing.md"
        original = tx.snapshot(archive, [route])[route]
        digest = "e2ab8a7ca9534aadffb754cc30a24a89f39530988d93d389b6dda1cbf21fd6d6"
        require(original and original.get("sha256") == digest
                and stamps.get(managed.ROUTING, {}).get("sha256") == digest, route)
        frozen[route] = original
        known.add(managed.ROUTING)
    verify_paths(known, stamps)
    return {name: kinds[name] for name in roots}, bindings, frozen


class Rehearsal:
    def __init__(self, parent=None):
        self.root = Path(tempfile.mkdtemp(prefix="offline-", dir=parent)).resolve()
        self.old = self.root / "old"
        self.new = self.root / "candidate"
        self.old.mkdir()
        self.pending = self.root / "recovery-required"
        self.current = self.root / "current"
        self.current.symlink_to("old")

    @property
    def home(self):
        target = os.readlink(self.current)
        require(target != self.pending.name, "切换未完成，需恢复")
        if target not in ("old", "candidate"):
            raise ValueError("未知副本")
        path = self.root / target
        if path.is_symlink() or not path.is_dir():
            raise ValueError("副本被替换")
        return path

    def prepare(self, repo, *, archive, cli=None, receipts=None, defaults=None):
        require(self.home == self.old and not self.new.exists(), "重复准备")
        require(archive.is_dir() and archive.resolve() == archive, "历史来源")
        self.before = inventory(self.old)
        self.archive = archive
        roots, bindings, self.history = legacy_roots(
            self.old, self.before, receipts or {}, archive, defaults is not None)
        expected = dict(roots)
        if defaults is not None:
            require(set(roots) == defaults and expected.pop("agent-repair", None) == "skill", "旧默认根")
            expected.update(dict.fromkeys(PUBLIC_MODULES, "module"))
        self.new.mkdir()
        source = Install(self.new, repo, () if defaults is not None else tuple(roots), cli=cli).source()
        if defaults is not None:
            require(source.routing, managed.ROUTING)
        lock = source.plan.lock
        require({r["name"]: r["kind"] for r in lock["roots"]} == expected, "根身份变化")
        actual = {r["name"]: set(r["cli"]) for r in source.plan.lock["packages"] if r["cli"]}
        require(actual == bindings, "CLI 绑定")
        source = replace(source, config=(self.old / managed.CONFIG).read_bytes())
        unexpected = inventory(self.new)
        require(not unexpected, sorted(unexpected))
        plan = managed.preview(self.new, source)
        managed.apply(self.new, source, plan.digest)
        replay = self.root / "replay"
        replay.mkdir()
        check = official.isolated(lock, source.candidates, source.cli, replay)
        require(check == managed.read(self.new), "按锁重装")
        # Routing is a default resource outside the official package lock.
        if source.routing is not None:
            with (replay / managed.ROUTING).open("xb") as route:
                route.write(source.routing)
            require((replay / managed.ROUTING).read_bytes() ==
                    (self.new / managed.ROUTING).read_bytes(), managed.ROUTING)
        self.after = inventory(self.new)
        verify_candidate(plan.changes, self.after)
        require(self.before == inventory(self.old), "准备期间旧副本外改")
        self._check_history()
        evidence = dict(directory=str(self.root), before=self.before, after=self.after,
                        archive=str(self.archive), history=self.history,
                        old_roots=roots, new_roots=expected, lock=lock)
        raw = json.dumps(evidence, sort_keys=True).encode()
        self.approval = sha256(raw).hexdigest()
        with (self.root / "plan.json").open("xb") as plan_file:
            plan_file.write(raw)
        return self.approval

    def _select(self, target, previous):
        # A killed writer may leave its staging link behind. Never reuse it.
        link = self.root / f"next-{uuid4().hex}"
        link.symlink_to(target.name)
        require(os.readlink(self.current) == previous.name, "选择器外改")
        link.replace(self.current)


    def _check_history(self):
        require(self.archive.is_dir() and self.archive.resolve() == self.archive, "历史来源")
        actual = tx.snapshot(self.archive, self.history)
        changed = [path for path in actual if actual[path] != self.history[path]]
        require(not changed, f"历史制品外改 {changed}")

    def _check(self):
        self._check_history()
        raw = (self.root / "plan.json").read_bytes()
        require(sha256(raw).hexdigest() == self.approval, "计划已变化")
        for tree, expected in ((self.old, self.before), (self.new, self.after)):
            actual = inventory(tree)
            changed = sorted(k for k in actual.keys() | expected.keys()
                             if actual.get(k) != expected.get(k))
            require(not changed, f"{tree.name} 外改 {changed}")

    def _log(self, event):
        fd = os.open(self.root / "events", os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(f"{self.approval} {event}\n")
            stream.flush()
            os.fsync(stream.fileno())

    def switch(self, approval, *, verify=managed.read):
        with tx.exclusive(self.root):
            require(approval == self.approval and self.home == self.old, "未批准")
            self._check()
            self._log("switch")
            previous = self.old
            try:
                # Keep current dangling until the acceptance record is durable.
                require(not os.path.lexists(self.pending), "恢复路径外改")
                self._select(self.pending, self.old)
                previous = self.pending
                verify(self.new)
                self._check()
                require(os.readlink(self.current) == previous.name, "选择器外改")
                self._log("accepted")
                self._select(self.new, self.pending)
                previous = self.new
                self._check()
                require(self.home == self.new, "选择器外改")
            except BaseException as error:
                require(os.readlink(self.current) == previous.name, "选择器外改")
                self._restore()
                self._log(f"failure {error}")
                raise

    def _restore(self):
        previous = self.pending if os.readlink(self.current) == self.pending.name else self.home
        self._check()
        if previous == self.old:
            return
        self._select(self.old, previous)
        self._check()
        require(self.home == self.old, "选择器外改")
        self._log("rollback")

    def restore(self):
        with tx.exclusive(self.root):
            self._restore()

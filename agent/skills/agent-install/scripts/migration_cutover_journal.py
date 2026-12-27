"""Per-leaf recovery for the installer subprocess and legacy cleanup."""
import hashlib
import os
import stat
import sys
import tempfile
from pathlib import Path

from migration_plan import _leaves, _owner, snapshot


def guard(path, root):
    for parent in path.parents:
        if parent.is_symlink():
            raise RuntimeError(f"unsafe parent: {parent}")
        if parent == root:
            return
    raise ValueError(f"outside root: {path}")


def destinations(args, plan, roots, external):
    """Expected file digests, link destinations, metadata and prune candidates."""
    store = args.store
    outputs = {}
    for rel, src in plan["planned"].items():
        outputs[store / rel] = plan["snapshots"][src]["sha256"]
    skills = set()
    selected = [(source.relative_to(args.agent_root), source) for source in roots]
    for rel, source in selected + external:
        if rel.parts[0] == "skills" and source.is_dir():
            skills.add(rel.parts[1])
        guard(store / rel, store)
        for leaf in _leaves(store / rel):
            outputs.setdefault(leaf, "prune")
    for name in ("configs", "manifest.lock", ".agent-install/ownership.json", "platform-discovery.json"):
        outputs[store / name] = "metadata"
    if args.plan_json is None:
        for category in {p.relative_to(args.agent_root).parts[0] for p in roots}:
            owner = _owner(args.agent_root / category)
            manifest = store / ".agent-install/manifests" / category / (owner + ".manifest")
            outputs[manifest] = "metadata"
    for agent in filter(None, args.agents.split(",")):
        if "/" in agent or agent in (".", ".."):
            raise ValueError(f"invalid IDE: {agent}")
        root = args.target / ("." + agent)
        if root.is_symlink():
            continue
        if args.scope in ("a", "m") or any(rel.startswith("modules/") for rel in plan["planned"]):
            outputs[root / "modules"] = store / "modules"
        if not (root / "skills").is_symlink():
            for name in skills:
                outputs[root / "skills" / name] = store / "skills" / name
    return outputs


class Journal:
    def __init__(self, args, plan, roots, external):
        self.args = args
        self.outputs = destinations(args, plan, roots, external)
        self.before = {}
        self.data = {}
        self.after = {}
        self.conflicts = []
        for path, expected in self.outputs.items():
            guard(path, self.root(path))
            info = snapshot(path)
            if expected == "metadata" and info["kind"] not in ("missing", "file"):
                raise RuntimeError(f"unsafe metadata: {path}")
            self.before[str(path)] = info

    def root(self, path):
        return self.args.store if path.is_relative_to(self.args.store) else self.args.target

    def metadata(self):
        """Predict exact installer outputs before starting it. Never infer ownership by path."""
        args = self.args
        store = args.store
        config = store / "configs"
        raw = self.data.get(config, b"").decode(errors="replace")
        workspace = next((line[11:] for line in raw.splitlines() if line.startswith("WORK_SPACE=")), "")
        for i, arg in enumerate(args.command):
            if arg == "--workspace":
                workspace = args.command[i + 1]
            elif arg.startswith("--workspace="):
                workspace = arg.partition("=")[2]
        if workspace:
            home = args.home.resolve()
            path = Path(workspace).expanduser().absolute()
            if path.is_dir() or path.parent.is_dir():
                path = path.resolve()
            value = str(path)
            if path.is_relative_to(home):
                value = str(Path("~") / path.relative_to(home))
            self.outputs[config] = hashlib.sha256(f"WORK_SPACE={value}\n".encode()).hexdigest()
        if args.plan_json is None:
            return
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from modules.platform.distribution import installation
        packages, owned = installation.merge_install_records(store, args.plan_json)
        # Reuse the actual serializers, isolated from the installation and only on a real run.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "manifest.lock").write_text(installation.write_lock(packages))
            installation.write_ownership(root, owned)
            installation.write_discovery(root, owned, list(filter(None, args.agents.split(","))))
            for path in _leaves(root):
                self.outputs[store / path.relative_to(root)] = snapshot(path)["sha256"]

    def begin(self):
        for path in self.outputs:
            guard(path, self.root(path))
            before = self.before[str(path)]
            if before["kind"] == "file":
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != before["sha256"]:
                    raise RuntimeError(f"changed file: {path}")
                self.data[path] = data
            if snapshot(path) != before:
                raise RuntimeError(f"changed path: {path}")

        self.metadata()

    def manifest_matches(self, path):
        category = path.parent.name
        root = self.args.agent_root / category
        previous = set(self.data.get(path, b"").decode().splitlines())
        names = {p.name for p in root.iterdir()
                 if not p.name.startswith(".") or p.name in (".DS_Store", ".pytest_cache", ".hypothesis")}
        if category == "skills":
            publish = {"agent-publish", "kb-publish"}
            names = (names - publish) | (publish & previous)
        lines = path.read_text().splitlines()
        return lines[:1] == ["# agent-install manifest v1"] and sorted(lines[1:]) == sorted(names)

    def capture(self, succeeded):
        for path, expected in self.outputs.items():
            try:
                guard(path, self.root(path))
                current = snapshot(path)
                if succeeded and path == self.args.store / "manifest.lock" and self.args.plan_json:
                    if current.get("sha256") != expected:
                        raise RuntimeError(f"unexpected lock: {path}")
                if current == self.before[str(path)]:
                    continue
                if current["kind"] == "missing" and expected == "prune":
                    self.after[path] = current
                elif isinstance(expected, Path):
                    if current["kind"] == "link" and path.resolve() == expected.resolve():
                        self.after[path] = current
                    else:
                        raise RuntimeError(f"unexpected link: {path}")
                elif current["kind"] == "file" and (
                        current["sha256"] == expected or (
                            expected == "metadata" and path.suffix == ".manifest"
                            and self.manifest_matches(path))):
                    self.after[path] = current
                else:
                    raise RuntimeError(f"unexpected output: {path}")
            except (OSError, RuntimeError, ValueError) as error:
                self.conflicts.append(str(error))
        if self.conflicts:
            raise RuntimeError("conflicts: " + ", ".join(self.conflicts))

    def removed(self, path, before, data):
        self.data[path] = data
        self.before[str(path)] = before
        self.after[path] = {"kind": "missing"}

    def restore(self, path, expected):
        guard(path, self.root(path))
        before = self.before[str(path)]
        if snapshot(path) != expected:
            raise RuntimeError(f"changed after installation: {path}")
        if before["kind"] == "missing":
            path.unlink()
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as directory:
            temp = Path(directory) / "restore"
            if before["kind"] == "link":
                temp.symlink_to(before["link_target"])
            elif before["kind"] == "file":
                temp.write_bytes(self.data[path])
                temp.chmod(stat.S_IMODE(before["mode"]))
                os.utime(temp, ns=(before["mtime_ns"],) * 2)
            else:
                raise RuntimeError(f"cannot restore non-leaf: {path}")
            guard(path, self.root(path))
            if snapshot(path) != expected:
                raise RuntimeError(f"changed during rollback: {path}")
            os.replace(temp, path)

    def rollback(self):
        for path, expected in reversed(self.after.items()):
            try:
                self.restore(path, expected)
            except (OSError, RuntimeError) as error:
                print(f"rollback conflict: {error}", file=sys.stderr)

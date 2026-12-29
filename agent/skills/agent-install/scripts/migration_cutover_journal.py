"""Per-leaf recovery for the installer subprocess and legacy cleanup."""
import hashlib
import os
import stat
import subprocess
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


def destinations(args, plan, roots, external, excluded):
    """Expected file digests, link destinations, metadata and prune candidates."""
    store = args.store
    outputs = {}
    for rel, src in plan["planned"].items():
        outputs[store / rel] = plan["snapshots"][src]["sha256"]
    skills = set()
    selected = [(source.relative_to(args.agent_root), source) for source in roots]
    for rel, source in selected + external:
        if rel.parts[0] == "skills":
            skills.add(rel.parts[1])
        guard(store / rel, store)
        for leaf in _leaves(store / rel):
            outputs.setdefault(leaf, "prune")
    for name in ("configs", "manifest.lock", ".agent-install/ownership.json",
                 ".agent-install/environment.json", "platform-discovery.json"):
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
                link = root / "skills" / name
                target = store / "skills" / name
                if name not in excluded:
                    outputs[link] = target
                elif link.is_symlink() and Path(os.path.normpath(link.parent / os.readlink(link))) == target:
                    outputs[link] = "prune"
    return outputs


def workspace_config(args):
    """Use the same read-only discovery, quoting and path rules as agent-cli.sh."""
    library = Path(__file__).resolve().parents[3] / "modules/core/foundation/scripts/lib/docsconfig.sh"
    workspace = ""
    for i, arg in enumerate(args.command):
        if arg == "--workspace":
            workspace = args.command[i + 1]
        elif arg.startswith("--workspace="):
            workspace = arg.partition("=")[2]
    script = """
        source "$1"
        value="$2"
        if [[ -z "$value" ]]; then
            cfg="$(docsconfig_find_path)"
            rd='' dd='' ar='' kt='' ad=''
            docsconfig_read_into "$cfg" rd dd ar kt ad
            source_config="$(docsconfig_configs_file "$ar" "$ad")"
            value="$(docsconfig_read_workspace_raw "$source_config")"
        fi
        [[ -n "$value" ]]
        # The installer creates HOME before formatting. Until then abs_path
        # cannot cd into an aliased HOME to resolve a direct child's parent.
        if [[ ! -d "$HOME" ]]; then
            value="$(abs_path "$value")"
            parent="$(abs_path "$(dirname "$value")")"
            if [[ "$parent" == "$(abs_path "$HOME")" ]]; then
                value="$parent/$(basename "$value")"
            fi
        fi
        formatted="$(docsconfig_format_root_for_write "$value")"
        printf 'WORK_SPACE=%s\\n' "$formatted"
    """
    result = subprocess.run([args.command[1], "-ec", script, "workspace", library, workspace],
                            stdout=subprocess.PIPE, env=dict(os.environ, HOME=str(args.home)))
    return result.stdout if result.returncode == 0 else None


class Journal:
    def __init__(self, args, plan, roots, external, excluded):
        self.args = args
        self.config = workspace_config(args)
        self.outputs = destinations(args, plan, roots, external, excluded)
        self.before = {}
        self.data = {}
        self.after = {}
        self.conflicts = []
        for path, expected in self.outputs.items():
            guard(path, self.root(path))
            info = snapshot(path)
            if expected == "metadata" and info["kind"] not in ("missing", "file"):
                raise RuntimeError(f"unsafe metadata: {path}")
            if info["kind"] == "file" and path in (
                    args.store / "manifest.lock", args.store / ".agent-install/environment.json"):
                import yaml

                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != info["sha256"]:
                    raise RuntimeError(f"changed metadata: {path}")
                try:
                    record = yaml.safe_load(raw)
                except yaml.YAMLError as exc:
                    raise ValueError(f"无法核验历史记录: {path}") from exc
                if isinstance(record, dict) and "schema" in record:
                    raise ValueError(f"历史工具拒绝处理新版记录: {path}")
            self.before[str(path)] = info

        if args.plan_json is not None:
            import install_records
            self.projection = install_records.project(args.store, args.plan_json)

    def root(self, path):
        return self.args.store if path.is_relative_to(self.args.store) else self.args.target

    def metadata(self):
        """Predict exact installer outputs before starting it. Never infer ownership by path."""
        args = self.args
        store = args.store
        config = store / "configs"
        if self.config:
            self.outputs[config] = hashlib.sha256(self.config).hexdigest()
        if args.plan_json is None:
            return
        import install_records
        agents = list(filter(None, args.agents.split(",")))
        for name, data in install_records.metadata(self.projection, agents).items():
            self.outputs[store / name] = hashlib.sha256(data).hexdigest()

    def begin(self):
        self.missing_dirs = set()
        for path in self.outputs:
            for parent in path.parents:
                if parent == self.root(path) or parent.is_symlink() or parent.exists():
                    break
                self.missing_dirs.add(parent)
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

    def capture_alias(self, path, current):
        # cp replaces a sibling symlink with a filtered tree. Only journal
        # leaves whose bytes match the source. Never recursively remove it.
        self.after[path] = current
        for rel, source in self.aliases[path].items():
            leaf = path / rel
            guard(leaf, path)
            info = snapshot(leaf)
            if info["kind"] != "file" or info["sha256"] != source["sha256"]:
                self.conflicts.append(f"unexpected materialized file: {leaf}")
                continue
            self.before[str(leaf)] = {"kind": "missing"}
            self.after[leaf] = info

    def capture(self, succeeded):
        for path, expected in self.outputs.items():
            try:
                guard(path, self.root(path))
                current = snapshot(path)
                if succeeded and self.args.plan_json and path in (
                        self.args.store / "manifest.lock", self.args.store / ".agent-install/environment.json",
                        self.args.store / ".agent-install/ownership.json", self.args.store / "platform-discovery.json"):
                    if current.get("sha256") != expected:
                        raise RuntimeError(f"unexpected installation metadata: {path}")
                if current == self.before[str(path)]:
                    continue
                if path in self.aliases and current["kind"] == "directory":
                    self.capture_alias(path, current)
                elif current["kind"] == "missing" and expected == "prune":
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
        if path in self.aliases and expected["kind"] == "directory":
            parents = {p for rel in self.aliases[path] for p in (path / rel).parents
                       if p.is_relative_to(path)}
            for directory in sorted(parents, reverse=True):
                guard(directory, self.root(path))
                directory.rmdir()
            expected = {"kind": "missing"}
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

        # Never prune a pre-existing directory or recurse into untracked content.
        for directory in sorted(self.missing_dirs, key=lambda p: len(p.parts), reverse=True):
            try:
                guard(directory, self.root(directory))
                directory.rmdir()
            except FileNotFoundError:
                continue
            except (OSError, RuntimeError) as error:
                print(f"rollback preserved directory: {error}", file=sys.stderr)

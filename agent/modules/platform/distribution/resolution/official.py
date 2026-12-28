"""Read immutable blobs from a designated Git checkout, never its working files."""
from hashlib import sha256
from pathlib import Path
import subprocess


def git(repo, *args):
    return subprocess.check_output(["git", "--no-optional-locks", "--no-replace-objects", "-C", repo, *args])


def head(repo, *, clean=False):
    if Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve() != repo.resolve():
        raise ValueError("必须指定 Git 仓库根")
    if clean and git(repo, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("须先提交全部输入")
    return git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()


def blobs(repo, revision, prefix):
    result = {}
    for line in git(repo, "ls-tree", "-rz", revision, "--", prefix).split(b"\0"):
        if not line:
            continue
        header, path = line.split(b"\t", 1)
        mode, kind, oid = header.decode().split()
        result[path.decode()] = (mode, oid)
    return result


def read(repo, entry):
    mode, oid = entry
    if mode not in ("100644", "100755"):
        raise ValueError("发行文件须为普通文件")
    return git(repo, "cat-file", "blob", oid)


def digest(raw):
    return sha256(raw).hexdigest()


def configured():
    import os
    location = os.environ.get("AGENT_OFFICIAL_GIT")
    if not location:
        raise ValueError("正式源缺失，请指定 AGENT_OFFICIAL_GIT")
    return Path(location).resolve(strict=True)


def artifact(row):
    return f"releases/{row['version']}/{row['name']}"


def tool_path(name, version):
    return f"releases/cli/{name}/{version}"


def checksums(lock):
    entries = {artifact(row): row["artifact_sha256"] for row in lock["packages"]}
    for row in lock["packages"]:
        for name, binding in row["cli"].items():
            entries[tool_path(name, binding["version"])] = binding["artifact_sha256"]
    return "".join(f"{value}  {path}\n" for path, value in sorted(entries.items())).encode()


class Index:
    """The trusted checkout is configured independently of user-supplied locks."""

    def __init__(self, *, clean=False):
        import json
        import re
        import sys
        from modules.core.development import packaging
        from . import v2

        self.repo = configured()
        self.revision = head(self.repo, clean=clean)
        if git(self.repo, "status", "--porcelain", "--untracked-files=all", "--", "releases/"):
            raise ValueError("正式源发行内容尚未提交")
        remote = git(self.repo, "remote").splitlines()
        identity = (git(self.repo, "remote", "get-url", "origin").strip()
                    if b"origin" in remote else str(self.repo).encode())
        self.source = "git/" + digest(identity)
        self.tree = blobs(self.repo, self.revision, "releases/")
        self.bundles = {}
        self.packages = {}
        self.tools = {}
        for path in self.tree:
            match = re.fullmatch(r"releases/([^/]+)/index.json", path)
            if not match:
                continue
            version = match[1]
            packaging.release(version)
            metadata = self.fetch(path)
            record = json.loads(metadata)
            if self.fetch(f"releases/{version}/compatibility.yaml") != metadata:
                raise ValueError("发行索引与验收记录不符")
            raw = self.fetch(f"releases/{version}/manifest.lock")
            lock = json.loads(raw)
            if (v2.dump_lock(lock) != raw or record["lock_sha256"] != digest(raw)
                    or lock["source"] != self.source or record["version"] != version
                    or lock["snapshot"] != record["commit"]
                    or not re.fullmatch("[a-f0-9]{40,64}", record["commit"])
                    or record["scope"]["roots"] != lock["roots"]
                    or record["scope"]["platform"] != lock["platform"]):
                raise ValueError("发行索引与锁不符")
            for check in ("full", "integration", "architecture", "install", "combination",
                          "baseline", "lock_sha256"):
                if not re.fullmatch("[a-f0-9]{64}", record[check]):
                    raise ValueError("缺少发行凭证")
            if not re.fullmatch("[a-f0-9]{32}", record["round_id"]):
                raise ValueError("缺少回归轮次")
            checks = checksums(lock)
            if self.fetch(f"releases/{version}/checksums.sha256") != checks:
                raise ValueError("发行摘要清单与锁不符")
            if lock["platform"] != sys.platform:
                continue
            self.bundles[version] = (raw, lock, record)
            for row in lock["packages"]:
                key = row["kind"], row["name"], row["version"]
                old = self.packages.setdefault(key, row)
                if old["artifact_sha256"] != row["artifact_sha256"]:
                    raise ValueError("同版制品冲突")
                for name, binding in row["cli"].items():
                    key = name, binding["version"]
                    if self.tools.setdefault(key, binding["artifact_sha256"]) != binding["artifact_sha256"]:
                        raise ValueError("同版 CLI 冲突")
        if head(self.repo, clean=clean) != self.revision:
            raise ValueError("发行源已变化")

    def fetch(self, path, expected=None):
        if path not in self.tree:
            raise ValueError(f"正式源缺件 {path}")
        data = read(self.repo, self.tree[path])
        if expected is not None and digest(data) != expected:
            raise ValueError(f"制品摘要不符 {path}")
        return data

    def upgrade_lock(self, selection):
        """Rebuild an exact selection from indexed roots, packages and CLI bindings."""
        import sys
        from modules.core.development import packaging
        from . import v2

        rows = []
        for item in selection["packages"]:
            key = item["kind"], item["name"], item["version"]
            row = self.packages[key]
            cli = {}
            for name, requirement in row["cli"].items():
                version = item["cli"][name]["version"]
                cli[name] = dict(requirement, version=version, artifact_sha256=self.tools[name, version])
            rows.append(dict(row, cli=cli))
        versions = {(r["kind"], r["name"]): packaging.release(r["version"]) for r in rows}
        for _, prior, _ in self.bundles.values():
            if prior["roots"] != selection["roots"]:
                continue
            old = {(r["kind"], r["name"]): packaging.release(r["version"]) for r in prior["packages"]}
            roots = [(r["kind"], r["name"]) for r in prior["roots"]]
            if not any(versions[k] > old[k] for k in roots):
                continue
            # Content-address the selection so unrelated later releases cannot invalidate it.
            lock = dict(schema=2, source=self.source, platform=sys.platform, snapshot="upgrade",
                        roots=prior["roots"], packages=rows)
            return dict(lock, snapshot="upgrade/" + digest(v2.dump_lock(lock)))
        raise ValueError("正式源缺少匹配的升级基线")

    def select(self, version=None, raw=None):
        matches = [bundle for number, bundle in self.bundles.items()
                   if (version is None or version == number) and (raw is None or raw == bundle[0])]
        if not matches and version is None and raw is not None:
            import json
            from . import v2

            selection = json.loads(raw)
            if str(selection.get("snapshot")).startswith("upgrade/"):
                lock = self.upgrade_lock(selection)
                expected = v2.dump_lock(lock)
                if expected == raw:
                    return raw, lock, {"lock_sha256": digest(expected)}
        if not matches or (version is None and raw is None):
            raise ValueError("正式源没有匹配的稳定版或精确锁")
        return matches[0]

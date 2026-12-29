"""Build only committed runtime inputs. The manifest fixes the final version."""
from dataclasses import dataclass
import json
import sys
from pathlib import PurePosixPath

from modules.core.development import packaging
from ..installation import artifacts
from ..resolution import official, v2
from ..resolution.official import digest


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


@dataclass(frozen=True)
class Package:
    raw: bytes
    effective: str
    manifest: dict


def build(repo, key):
    return _build(repo, official.head(repo, clean=True), key)


def _build(repo, revision, key):
    kind, name = packaging.identity(*key)
    prefix = f"agent/{kind}s/{name}/"
    tree = official.blobs(repo, revision, prefix)
    manifest = packaging.parse_manifest(official.read(repo, tree[prefix + "manifest.yaml"]))
    if packaging.validate_v2(manifest) != key:
        raise ValueError("包身份错误")
    dist = manifest["distribution"]
    dist.pop("dev", None)
    dist["include"] = sorted(set(dist["include"]))
    files = {}
    for path, entry in tree.items():
        rel = path.removeprefix(prefix)
        if any(PurePosixPath(rel).is_relative_to(p) for p in dist["include"]):
            files[rel] = official.read(repo, entry), entry[0] == "100755"
    files["manifest.yaml"] = canonical({k: v for k, v in manifest.items() if k != "version"}), False
    effective = digest(artifacts.encode(files))
    files["manifest.yaml"] = canonical(manifest), False
    raw = artifacts.encode(files)
    artifacts.decode(raw)
    return Package(raw, effective, manifest)


def _candidate(index, key, package, context):
    """An edit to the release number alone must not manufacture a new package."""
    number = package.manifest["version"]
    raw = package.raw
    previous = [r for (k, n, _), r in index.packages.items() if (k, n) == key]
    if previous and (*key, number) not in index.packages:
        latest = max(previous, key=lambda r: packaging.release(r["version"]))
        if packaging.release(number) <= packaging.release(latest["version"]):
            raise ValueError("发行号不得回退")
        files = {name: (item.data, bool(item.mode & 0o111))
                 for name, item in artifacts.decode(raw).items()}
        files["manifest.yaml"] = canonical(dict(package.manifest, version=latest["version"])), False
        original = artifacts.encode(files)
        if digest(original) == latest["artifact_sha256"]:
            raw = original
    return artifacts.candidate(raw, **context)


def plan(repo, request, index):
    from ..installation.official import catalog

    revision = official.head(repo, clean=True)
    if set(request) - {"roots", "acceptance", "version", "cli"}:
        raise ValueError("发行输入包含未知字段")
    version = request["version"]
    packaging.release(version)
    ctx = dict(source=index.source, snapshot=revision, platform=sys.platform)
    roots = {packaging.identity(*key.split(":", 1)): spec for key, spec in request["roots"].items()}
    suite = request.get("acceptance")
    if (not isinstance(suite, str) or not suite.startswith("agent/dev/")
            or ".." in PurePosixPath(suite).parts or not suite.endswith(".py")
            or not PurePosixPath(suite).name.startswith("test_")):
        raise ValueError("须指定组合验收用例")
    test = official.read(repo, official.blobs(repo, revision, suite)[suite])
    if (repo / suite).read_bytes() != test:
        raise ValueError("组合验收文件与提交不一致")
    if index.bundles:
        catalog(index)
    pending = list(roots)
    packages = {}
    while pending:
        key = pending.pop()
        if key not in packages:
            pkg = packages[key] = _build(repo, revision, key)
            pending.extend(("module", dep) for dep in pkg.manifest.get("dependencies", {}))
    candidates = [_candidate(index, key, pkg, ctx) for key, pkg in packages.items()]
    tools = []
    for name, number in request.get("cli", {}).items():
        packaging.identity("skill", name)
        packaging.contract(number)
        path = f"agent/cli/{name}/{number}"
        raw = official.read(repo, official.blobs(repo, revision, path)[path])
        tools.append(v2.CliCandidate(**ctx, name=name, version=number, artifact=raw))
    resolved = v2.solve(roots, candidates, cli=tools, **ctx)
    lock = resolved.lock
    scope = dict(roots=lock["roots"], platform=sys.platform, suite=suite, suite_sha256=digest(test))

    def same_scope(record):
        # The suite digest binds this run, while the suite path identifies its scope.
        return dict(record["scope"], suite_sha256=scope["suite_sha256"]) == scope

    releases, writes, effective = [], {}, {}
    for row in lock["packages"]:
        kind, name, number = row["kind"], row["name"], row["version"]
        pkg = packages[kind, name]
        effective[kind + ":" + name] = pkg.effective
        path = official.artifact(row)
        old = index.packages.get((kind, name, number))
        if old:
            if row["artifact_sha256"] != old["artifact_sha256"]:
                raise ValueError(f"同版制品漂移 {name}")
            if not any(same_scope(record) and row in prior["packages"]
                       for _, prior, record in index.bundles.values()):
                raise ValueError(f"复用验收范围不符 {name}")
            continue
        if path in writes or path in index.tree:
            raise ValueError("发行路径冲突")
        writes[path] = pkg.raw
        releases.append(dict(kind=kind, name=name, version=number, artifact=path,
                             digest=digest(pkg.raw), tag=f"{kind}s/{name}/v{number}"))
    for tool in tools:
        path = official.tool_path(tool.name, tool.version)
        if path in index.tree:
            index.fetch(path, digest(tool.artifact))
        elif (tool.name, tool.version) not in {(n, b["version"]) for p in lock["packages"]
                                               for n, b in p["cli"].items()}:
            raise ValueError("未使用的 CLI")
        else:
            writes[path] = tool.artifact
    if releases and version in index.bundles:
        raise ValueError("组合版本冲突")
    if not releases:
        for _, prior, record in index.bundles.values():
            if same_scope(record) and prior["packages"] == lock["packages"]:
                lock = prior
                version = record["version"]
                # Rebind the exact same bytes to the already published snapshot.
                ctx["snapshot"] = lock["snapshot"]
                candidates = [artifacts.candidate(item.artifact, **ctx) for item in candidates]
                tools = [v2.CliCandidate(**ctx, name=t.name, version=t.version, artifact=t.artifact)
                         for t in tools]
                break
        else:
            raise ValueError("没有可复用的已验收组合")
    result = dict(version=version, commit=revision, source=index.source, index=index.revision,
                  releases=releases, effective=effective, scope=scope, lock=lock,
                  lock_sha256=digest(v2.dump_lock(lock)))
    return result, writes, candidates, tools


def batch(index, result, payload, evidence):
    """Prepare a batch without writing, authorizing or contacting a destination."""
    from modules.core.foundation.common.filesystem import transaction as tx

    folder = "releases/" + result["version"]
    raw = v2.dump_lock(result["lock"])
    metadata = {k: result[k] for k in ("version", "commit", "scope", "effective", "lock_sha256")}
    metadata.update(evidence)
    files = {folder + "/manifest.lock": raw, folder + "/checksums.sha256": official.checksums(result["lock"]),
             folder + "/compatibility.yaml": canonical(metadata),
             folder + "/index.json": canonical(metadata), folder + "/plan.json": canonical(result)}
    if files.keys() & payload.keys() or files.keys() & index.tree.keys():
        raise ValueError("禁止覆盖历史记录")
    return {path: tx.File(data) for path, data in (payload | files).items()}


def deliver(result, actions, destination):
    """Isolated adapter only. Report completed and uncertain operations separately."""
    completed = ["record"] if result["releases"] else []
    for action in actions:
        for item in result["releases"]:
            target = action + ":" + item["tag"]
            try:
                destination(action, item["tag"], result["commit"], result["source"])
            except Exception as exc:
                return dict(completed=completed, stopped=target, error=str(exc))
            completed.append(target)
    return dict(completed=completed)

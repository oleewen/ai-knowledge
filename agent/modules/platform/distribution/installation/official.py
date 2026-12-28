"""Public verified Git catalog for installation and upgrade."""
import sys

from ..resolution import official, v2
from . import artifacts, managed


def catalog(index, bundle=None):
    """Replay every contributing lock before exposing any upgrade candidates."""
    ctx = dict(source=index.source, platform=sys.platform, snapshot=index.revision)
    candidates, tools = {}, {}
    for raw, lock, record in ([bundle] if bundle else index.bundles.values()):
        context = dict(ctx, snapshot=lock["snapshot"])
        pool, bound = [], {}
        for row in lock["packages"]:
            key = row["kind"], row["name"], row["version"]
            data = index.fetch(official.artifact(row), row["artifact_sha256"])
            candidates[key] = data
            pool.append(artifacts.candidate(data, **context))
            for name, binding in row["cli"].items():
                version = binding["version"]
                data = index.fetch(official.tool_path(name, version), binding["artifact_sha256"])
                tools[name, version] = data
                bound[name, version] = v2.CliCandidate(**context, name=name, version=version, artifact=data)
        v2.replay(raw, pool, **context, cli=bound.values(), lock_sha256=record["lock_sha256"])
        if bundle:
            return context, pool, tuple(bound.values())
    if not candidates:
        raise ValueError("正式源没有兼容平台的制品")
    return (ctx, [artifacts.candidate(data, **ctx) for data in candidates.values()],
            tuple(v2.CliCandidate(**ctx, name=n, version=v, artifact=data)
                  for (n, v), data in tools.items()))


def isolated(lock, candidates, tools, home):
    source = managed.Source(v2.Plan(lock, {}, ()), candidates, artifacts.unpack, ides=("codex",),
                            cli=tools, unpack_cli=managed.python_cli)
    preview = managed.preview(home, source)
    managed.apply(home, source, preview.digest)
    state = managed.read(home)
    if (state != preview.environment or managed.preview(home, source).changes
            or (home / managed.LOCK).read_bytes() != v2.dump_lock(lock)):
        raise ValueError("隔离安装未精确复现")
    return state


def pin_upgrade(plan, revision):
    """Reopen the same index and replay only the selected artifacts."""
    index = official.Index()
    if index.revision != revision:
        raise ValueError("升级索引已变化")
    lock = index.upgrade_lock(plan.lock)
    if dict(lock, snapshot=revision) != plan.lock:
        raise ValueError("升级选择与正式索引不符")
    context, pool, tools = catalog(index, index.select(raw=v2.dump_lock(lock)))
    return v2.Plan(lock, plan.changes, plan.joint), context, pool, tools


def provider(source, raw=None):
    index = official.Index()
    if source != index.source:
        raise ValueError("正式源不匹配")
    return catalog(index, index.select(raw=raw) if raw is not None else None)


def install(home, *, version=None, lockfile=None, names=None, approval=None, downgrade=False):
    from pathlib import Path
    from .source_install import _versions

    def request():
        index = official.Index()
        bundle = index.select(version, lockfile.read_bytes() if lockfile is not None else None)
        raw, lock, _ = bundle
        _, pool, tools = catalog(index, bundle)
        if names is not None:
            roots = lock["roots"]
            if len(names) != len(roots) or not all(
                    sum(name in (r["name"], r["kind"] + ":" + r["name"]) for r in roots) == 1
                    for name in names) or not all(
                    sum(name in (r["name"], r["kind"] + ":" + r["name"]) for name in names) == 1
                    for r in roots):
                raise ValueError("附加选择与锁不符")
        previous = managed.read(home) or {}
        if previous and previous["lock"]["source"] != index.source:
            raise ValueError("已装来源与正式源冲突")
        if approval is not None and _versions(previous, lock)[1] and not downgrade:
            raise ValueError("须明确确认降级")
        return managed.Source(v2.Plan(lock, {}, ()), pool, artifacts.unpack, cli=tools,
                              ides=None if previous else ("codex",), unpack_cli=managed.python_cli,
                              evidence=official.digest(raw))

    if approval is not None and home.samefile(Path.home()):
        raise ValueError("仅限隔离目标")
    previous = managed.read(home) or {}
    result = (managed.preview(home, request) if approval is None
              else managed.apply(home, request, approval))
    lock = result.environment["lock"]
    versions, downgrades = _versions(previous, lock)
    return dict(lock=lock, approval=result.digest, source=lock["source"], versions=versions,
                downgrades=downgrades, target=str(home.resolve()), changes=sorted(result.changes),
                protected=result.protected, conflicts=sorted(result.conflicts), retire=result.retire,
                links=result.environment["links"], owners=result.environment["files"])

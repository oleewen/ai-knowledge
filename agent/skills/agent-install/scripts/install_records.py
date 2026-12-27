"""Shared shell metadata projection for preview, transaction journal and activation."""
from pathlib import Path

from modules.platform.distribution import installation as api
from modules.platform.distribution.installation import environment as env


def project(store, plan):
    locked, owned = api.merge_install_records(store, plan)
    packages = owned["packages"]
    api.validate_lock(owned, locked)
    names = {item["name"] for item in packages}
    if len(names) != len(packages) or len(locked) != len(packages):
        raise api.InstallPlanError("duplicate installation records")

    state = env._inside(store, env.STATE)
    previous = env._read_state(store) if state.exists() else {"roots": [], "packages": []}
    prior = {item["name"]: item for item in previous["packages"]}
    if len(prior) != len(previous["packages"]) or not prior.keys() <= names:
        raise api.InstallPlanError("inconsistent environment records")
    # Pre-environment installs lost their explicit selection. Keep such packages
    # as roots so removing a different root cannot silently remove them.
    selected = {item["name"] for item in plan["packages"]}
    roots = set(previous["roots"]) | set(plan["requested"]) | (names - selected - prior.keys())
    if not roots <= names:
        raise api.InstallPlanError("unknown installation root")

    records = []
    for item in packages:
        name = item["name"]
        rel = item["kind"] + "s/" + name
        path = env._inside(store, rel)
        record = dict(item, target=rel, store_path=rel)
        if name in selected:
            if item["store_path"] != rel:
                raise api.InstallPlanError(f"noncanonical installation path: {name}")
            record["files"] = env._files(item)
        else:
            # Unselected sources may have moved or advanced. Trust only the
            # locked installed bytes, never an old absolute IDE target.
            if api.artifact_digest_of_dir(path, item["manifest_digest"]) != item["artifact_digest"]:
                raise api.InstallPlanError(f"retained package changed: {name}")
            if name in prior and env._exact(prior[name]) == env._exact(record):
                record["files"] = prior[name]["files"]
            else:
                record["files"] = env._files(dict(item, source=str(path)))
            env._check_installed(path, record, repair=False)
        records.append(record)
    env._check_disjoint_paths(records)
    return locked, dict(version=1, roots=sorted(roots), packages=records)


def write(destination: Path, projection, agents, *, activate=False, fail_discovery=False):
    locked, state = projection
    if activate:
        for record in state["packages"]:
            path = env._inside(destination, record["store_path"])
            env._check_installed(path, record, repair=False)
    api.write_ownership(destination, state)
    (destination / env.STATE).write_text(api.serialize_plan(state), encoding="utf-8")
    (destination / "manifest.lock").write_text(api.write_lock(locked), encoding="utf-8")
    if fail_discovery:
        raise SystemExit("平台发现入口切换失败")
    api.write_discovery(destination, state, agents)

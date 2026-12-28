"""盘点指定 Git 基线。源码历史只证明本地出现过相应版本。"""
import ast
import platform
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import yaml


def source_versions(git, base):
    patch = git("log", "--format=", "--no-renames", "-U0", base, "--",
                "agent/modules/**/manifest.yaml", "agent/skills/**/manifest.yaml")
    history = defaultdict(list)
    path = None
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+version:") and path:
            value = str(yaml.safe_load(line[1:])["version"])
            if value not in history[path]:
                history[path].append(value)
    return history


def imports(repo, manifests):
    """保留绝对 Python 导入原文及位置，供核对清单以外的直接引用。"""
    paths = {Path(name).parent for name in manifests}
    for top in ("modules", "skills"):
        for file in sorted((repo / "agent" / top).rglob("*.py")):
            relative = file.relative_to(repo)
            owner = next((p for p in relative.parents if p in paths), None)
            if not owner or {"tests", "evals"} & set(relative.parts):
                continue
            for node in ast.walk(ast.parse(file.read_bytes())):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    statement = ast.unparse(node)
                    if "modules." in statement:
                        yield dict(consumer=manifests[str(owner / "manifest.yaml")]["name"],
                                   file=str(relative), line=node.lineno, statement=statement)


def inventory(fixture, root, base, bash):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, env=fixture.env, text=True)

    repo = fixture.repo
    manifests = {str(path.relative_to(repo)): yaml.safe_load(path.read_text())
                 for top in ("modules", "skills")
                 for path in sorted((fixture.agent / top).rglob("manifest.yaml"))}
    edges = [dict(consumer=m["name"], provider=name, constraint=span)
             for m in manifests.values() for name, span in (m.get("dependencies") or {}).items()]
    fixture.start("default")
    default = fixture.plan()
    config = "source agent/skills/agent-install/scripts/agent-config.sh; "
    dirs = fixture.run([bash, "-c", config +
                        'for ide in "${!AGENT_DIR_MAP[@]}"; do echo "$ide $(get_agent_dir "$ide")"; done'])
    selectors = {key: fixture.run([bash, "-c", config + "normalize_agents " + key]).stdout.strip()
                 for key in ("a", "all")}
    public = {}
    for path, m in manifests.items():
        if m["name"] in {"sdd", "knowledge/ontology/model"}:
            fields = ("version", "contract_version", "schema_version", "exports")
            public[m["name"]] = {k: m.get(k) for k in fields}
            public[m["name"]]["missing_exports"] = [
                value for value in m["exports"].values() if not (repo / Path(path).parent / value).exists()]
    other = {key: sum(len(group) for m in manifests.values() for group in m.get(key, {}).values())
             for key in ("optional_dependencies", "capabilities")}
    other["dev_dependencies"] = sum(len(m.get("dev_dependencies", {})) for m in manifests.values())
    return dict(
        platform_dirs=dict(sorted(line.split() for line in dirs.stdout.splitlines())),
        agent_selectors=selectors, public=public, other_edges=other,
        platform=platform.platform(), python=platform.python_version(), yaml=yaml.__version__,
        bash=fixture.run([bash, "--version"]).stdout.splitlines()[0], git=git("--version").strip(),
        tags=git("tag", "-l", "skills/*/v*", "modules/*/v*").splitlines(),
        releases=git("ls-tree", "-r", "--name-only", base, "--", "releases").splitlines(),
        shallow=git("rev-parse", "--is-shallow-repository").strip(),
        history=source_versions(git, base), manifests=manifests,
        counts=Counter(m["kind"] for m in manifests.values()),
        contracts=Counter(str(m.get("contract_version", "missing")) for m in manifests.values()),
        units=[k for k, m in manifests.items() if m["name"] != "core/foundation/scripts/lib"],
        default={k: default[k] for k in ("requested", "order")},
        edges=edges, imports=list(imports(repo, manifests)),
        model_consumers=[e["consumer"] for e in edges if e["provider"] == "knowledge/ontology/model"],
    )

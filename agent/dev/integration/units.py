"""110 个独立发布单元清单。兼容库 `core/foundation/scripts/lib` 不计发布单元。"""
from __future__ import annotations

from pathlib import Path

import yaml

# 实际发布清单：69 模块 + 41 技能。顺序按路径稳定排列。
RELEASE_UNITS = (
    "agent/modules/core/collaboration/interaction/authorization",
    "agent/modules/core/collaboration/interaction/clarification",
    "agent/modules/core/collaboration/interaction/grilling",
    "agent/modules/core/collaboration/interaction/questioning",
    "agent/modules/core/collaboration/session/todo",
    "agent/modules/core/collaboration/workflow/cycle",
    "agent/modules/core/collaboration/workflow/light-flow",
    "agent/modules/core/collaboration/workflow/model",
    "agent/modules/core/development/modules",
    "agent/modules/core/development/packaging",
    "agent/modules/core/development/skills",
    "agent/modules/core/engineering/common",
    "agent/modules/core/engineering/sdd",
    "agent/modules/core/engineering/stacks/build-tools/maven",
    "agent/modules/core/engineering/stacks/frameworks/spring",
    "agent/modules/core/engineering/stacks/languages/java",
    "agent/modules/core/engineering/stacks/middleware/dubbo",
    "agent/modules/core/foundation/agent/cli",
    "agent/modules/core/foundation/agent/config",
    "agent/modules/core/foundation/agent/resources",
    "agent/modules/core/foundation/agent/workspace",
    "agent/modules/core/foundation/common/filesystem",
    "agent/modules/core/foundation/common/git",
    "agent/modules/core/foundation/common/logging",
    "agent/modules/core/foundation/common/markdown",
    "agent/modules/core/foundation/common/runtime",
    "agent/modules/core/writing",
    "agent/modules/knowledge/authoring/authoring/governance",
    "agent/modules/knowledge/authoring/authoring/handoff",
    "agent/modules/knowledge/authoring/authoring/overview",
    "agent/modules/knowledge/authoring/maintenance/merge",
    "agent/modules/knowledge/authoring/maintenance/revise",
    "agent/modules/knowledge/authoring/maintenance/tag",
    "agent/modules/knowledge/authoring/production/archive",
    "agent/modules/knowledge/authoring/production/build",
    "agent/modules/knowledge/authoring/production/distill",
    "agent/modules/knowledge/authoring/production/extract",
    "agent/modules/knowledge/federation",
    "agent/modules/knowledge/indexing/blocks",
    "agent/modules/knowledge/indexing/navigation",
    "agent/modules/knowledge/indexing/scanning",
    "agent/modules/knowledge/instance/cli",
    "agent/modules/knowledge/instance/document",
    "agent/modules/knowledge/instance/exchange",
    "agent/modules/knowledge/instance/identity",
    "agent/modules/knowledge/ontology/cli",
    "agent/modules/knowledge/ontology/engine",
    "agent/modules/knowledge/ontology/model",
    "agent/modules/knowledge/ontology/query",
    "agent/modules/knowledge/ontology/storage",
    "agent/modules/platform/distribution/bootstrap",
    "agent/modules/platform/distribution/catalog",
    "agent/modules/platform/distribution/installation",
    "agent/modules/platform/distribution/publishing",
    "agent/modules/platform/distribution/resolution",
    "agent/modules/platform/distribution/upgrade",
    "agent/modules/platform/validation/contracts",
    "agent/modules/platform/validation/engine",
    "agent/modules/platform/validation/reporting",
    "agent/modules/sdx/analysis",
    "agent/modules/sdx/architecture",
    "agent/modules/sdx/decision",
    "agent/modules/sdx/design",
    "agent/modules/sdx/domains",
    "agent/modules/sdx/prd",
    "agent/modules/sdx/shared",
    "agent/modules/sdx/solution",
    "agent/modules/sdx/srs",
    "agent/modules/sdx/testing",
    "agent/skills/agent-install",
    "agent/skills/agent-publish",
    "agent/skills/agent-remove",
    "agent/skills/agent-repair",
    "agent/skills/agent-upgrade",
    "agent/skills/code-review",
    "agent/skills/doc-merge",
    "agent/skills/doc-review",
    "agent/skills/doc-revise",
    "agent/skills/doc-simplify",
    "agent/skills/grilling",
    "agent/skills/implement",
    "agent/skills/implement-spec",
    "agent/skills/kb-install",
    "agent/skills/kb-link",
    "agent/skills/kb-publish",
    "agent/skills/kb-reset",
    "agent/skills/kb-upgrade",
    "agent/skills/kn-agent",
    "agent/skills/kn-archive",
    "agent/skills/kn-build",
    "agent/skills/kn-distill",
    "agent/skills/kn-extract",
    "agent/skills/kn-index",
    "agent/skills/kn-ontology",
    "agent/skills/kn-review",
    "agent/skills/kn-tag",
    "agent/skills/sdx-analysis",
    "agent/skills/sdx-architecture",
    "agent/skills/sdx-decision",
    "agent/skills/sdx-design",
    "agent/skills/sdx-domain-division",
    "agent/skills/sdx-fsd",
    "agent/skills/sdx-prd",
    "agent/skills/sdx-review",
    "agent/skills/sdx-solution",
    "agent/skills/sdx-srs",
    "agent/skills/sdx-test",
    "agent/skills/tdd",
    "agent/skills/to-spec",
    "agent/skills/to-tickets",
)


def iter_release_units(repo: Path) -> tuple[str, ...]:
    found = []
    modules = Path(repo) / "agent" / "modules"
    skills = Path(repo) / "agent" / "skills"
    for manifest in sorted(modules.rglob("manifest.yaml")):
        rel = manifest.parent.relative_to(repo).as_posix()
        if rel == "agent/modules/core/foundation/scripts/lib":
            continue
        found.append(rel)
    for skill in sorted(skills.iterdir()):
        if (skill / "SKILL.md").is_file() and (skill / "manifest.yaml").is_file():
            found.append(skill.relative_to(repo).as_posix())
    return tuple(found)


def package_root(repo: Path, unit: str) -> Path:
    return Path(repo) / unit


def load_manifest(repo: Path, unit: str) -> dict:
    path = package_root(repo, unit) / "manifest.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"清单不是映射: {unit}")
    return data


def package_name(repo: Path, unit: str) -> str:
    name = str(load_manifest(repo, unit).get("name") or "").strip()
    if not name:
        raise ValueError(f"清单缺少 name: {unit}")
    return name


def store_relpath(repo: Path, unit: str) -> str:
    manifest = load_manifest(repo, unit)
    kind = str(manifest.get("kind") or "")
    name = package_name(repo, unit)
    if kind == "skill":
        return f"skills/{name}"
    return f"modules/{name}"


COMPAT_LIB = "agent/modules/core/foundation/scripts/lib"

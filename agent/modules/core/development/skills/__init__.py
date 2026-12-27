"""技能入口、渐进披露与发行资源检查。"""
from pathlib import Path
import re

import yaml

from ..packaging import identity, load, matches

_FILES = {"SKILL.md", "manifest.yaml", "LICENSE"}
_DIRS = {"agents", "references", "scripts", "assets"}
_REQUIRED = {"SKILL.md", "manifest.yaml", "agents/openai.yaml", "references/gates.md",
             "references/workflow.md", "references/gotchas.md"}
_SECTIONS = ["边界", "最短路径", "最少输入 / 风险约束", "产出"]


def _prose(lines):
    fence = None
    for line in lines:
        if fence:
            if re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = None
        elif marker := re.match(r" {0,3}(`{3,}|~{3,})", line):
            fence = marker[1]
        else:
            yield line.strip()


def _links(text):
    return {href for href in re.findall(r"\[[^\]]*\]\(([^)#\s]+)(?:#[^)]*)?\)", text)
            if not re.match(r"[a-zA-Z][\w+.-]*:", href)}


def _entry(root):
    lines = (root / "SKILL.md").read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:] or len(lines) > 55:
        raise ValueError("invalid skill header or length")
    end = lines.index("---", 1)
    meta = yaml.safe_load("\n".join(lines[1:end]))
    if (not isinstance(meta, dict) or meta.get("name") != root.name
            or not isinstance(meta.get("description"), str) or not meta["description"].strip()
            or len(meta["description"]) > 1024):
        raise ValueError("invalid skill metadata")
    body = "\n".join(_prose(lines[end+1:]))
    sections = re.split(r"^##\s+(.+)$", body, flags=re.M)
    if (len(re.findall(r"^# +\S", body, re.M)) != 1 or not re.search(r"^# +\S", sections[0], re.M)
            or sections[1::2] not in (_SECTIONS, _SECTIONS + ["评测 / 脚本"])
            or not all(part.strip() for part in sections[2::2])):
        raise ValueError("invalid skill headings")
    if not re.search(r"^\| *负责 *\| *不负责 *\|$", sections[2], re.M):
        raise ValueError("missing boundary table")
    if (not {"references/gates.md", "references/workflow.md"} <= _links(sections[4])
            or "references/gates.md" not in _links(sections[6])):
        raise ValueError("missing workflow or gate links")


def _dependencies(root, data):
    modules = root.parent.parent / "modules"
    # 安装器也接受旧模块清单和目录导出。只校验技能直接使用的公开接口。
    exports = set()
    for name, spec in data["dependencies"].items():
        identity("module", name)
        folder = modules / name
        manifest = folder / "manifest.yaml"
        if not manifest.is_file() or manifest.resolve() != manifest:
            raise ValueError(f"missing dependency: {name}")
        item = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        if (not isinstance(item, dict) or item.get("kind") != "module" or item.get("name") != name
                or not matches(item.get("version"), spec)):
            raise ValueError(f"incompatible dependency: {name}")
        for rel in item.get("exports", {}).values():
            path = folder / rel
            if not path.exists() or not path.resolve().is_relative_to(folder):
                raise ValueError(f"missing dependency export: {path}")
            exports.add(path.resolve())
    return exports


def _navigation(root, included, exports):
    refs = root / "references"
    index = refs / "README.md"
    docs = set(refs.rglob("*.md")) - {index}
    if len(docs) >= 4 and not index.is_file():
        raise ValueError("missing reference index")
    if index.exists():
        docs.add(index)
    for doc in docs | {root / "SKILL.md"} | set((root / "assets").rglob("*.md")):
        links = _links("\n".join(_prose(doc.read_text(encoding="utf-8").splitlines())))
        targets = {(doc.parent / href).resolve() for href in links}
        if doc == index and (missing := docs - targets - {index}):
            raise ValueError(f"unindexed references: {missing}")
        for path in {doc, *targets}:
            if path.is_relative_to(root):
                if not path.is_file() or not any(path.is_relative_to(p) for p in included):
                    raise ValueError(f"unpublished link in {doc}: {path}")
            elif not path.is_file() or (exports is not None and path not in exports):
                raise ValueError(f"invalid external link in {doc}: {path}")


def check_skill(root, *, runtime=False):
    """默认检查源码。安装后显式选择运行包，核验直接依赖及直接导出。"""
    root = Path(root).resolve()
    data = load(root)
    if (data["kind"] != "skill" or root.name != data["name"] or "dependencies" not in data
            or "SKILL.md" not in data["exports"].values()):
        raise ValueError(f"invalid skill layout: {root}")
    dirs = _DIRS if runtime else _DIRS | {"evals", "tests"}
    for child in root.iterdir():
        if child.name not in (dirs if child.is_dir() else _FILES):
            raise ValueError(f"unexpected skill resource: {child}")
    included = [root / path for path in data["distribution"]["include"]]
    for name in _REQUIRED | ({"LICENSE"} if (root / "LICENSE").exists() else set()):
        path = root / name
        if not path.is_file() or not any(path.is_relative_to(p) for p in included):
            raise ValueError(f"missing runtime resource: {path}")
    if not runtime and not (root / "evals/routing.json").is_file():
        raise ValueError("missing source routing cases")
    for asset in (root / "assets").glob("*.md"):
        if not asset.name.endswith("-template.md"):
            raise ValueError(f"invalid template name: {asset}")
    _entry(root)
    _navigation(root, included, _dependencies(root, data) if runtime else None)
    return "skill", root.name

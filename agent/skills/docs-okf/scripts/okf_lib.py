#!/usr/bin/env python3
# OKF 共享库：frontmatter、type 映射见 agent/semantics/schema/okf.md；concept 路径见 agent/layouts/knowledge/tree.md

from __future__ import annotations

import re
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

OKF_RESERVED_NAMES = frozenset({
    "index.md", "log.md", "INDEX-GUIDE.md", "KNOWLEDGE-INDEX.md", "TODO-LIST.md",
})
FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)

# OKF v1 frontmatter 必填 9 字段（SSOT：agent/semantics/schema/okf.md §2）
REQUIRED_FRONTMATTER_FIELDS = (
    "type",
    "title",
    "description",
    "tags",
    "timestamp",
    "id",
    "perspective",
    "hierarchy",
    "layer_scope",
)

# OKF 正文三段中文落地标题；旧英文标题仅作为迁移兼容输入（ADR-001 废除证据段）
REQUIRED_SECTIONS = ("关系", "跨视角", "详细说明")
LEGACY_SECTION_ALIASES = {
    "Relations": "关系",
    "Cross-perspective": "跨视角",
    "Details": "详细说明",
}
ALL_SECTION_TITLES = frozenset(REQUIRED_SECTIONS) | frozenset(LEGACY_SECTION_ALIASES.keys())

# OKF v1 合法 perspective 枚举
VALID_PERSPECTIVES = frozenset({"business", "product", "application", "data", "technical"})

# OKF v1 合法 layer_scope 枚举（okf-spec §2 / §11.1：application / system / solution / company）
VALID_LAYER_SCOPES = frozenset({"application", "system", "solution", "company"})

# OKF v1 冻结语义：本仓 flat v1 frontmatter 统一北京时间 +08:00（okf.md §2）。
ISO8601_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")

# Profile v2（嵌套 ontology 块）按 schema.json 的 timezone_forms 接受 Z 或 ±HH:MM。
ISO8601_TZ_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})$")


def parse_iso8601(value: str) -> datetime:

    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    return datetime.fromisoformat(normalized)


def find_repo_root(start: Path) -> Path:
    """向上查找仓库根；调用方可传提示路径，软链入口优先。"""
    hint_value = os.environ.get("DOCS_OKF_REPO_ABS")
    hint = Path(hint_value).expanduser() if hint_value else None
    physical = start.resolve()
    if hint is not None and hint.is_dir():
        physical = hint
    lexical = start if start.is_absolute() else Path.cwd() / start
    lexical = Path(os.path.normpath(str(lexical)))

    seen = set()
    for p in (physical, *physical.parents, lexical, *lexical.parents):
        if p in seen:
            continue
        seen.add(p)
        if (p / ".docsconfig").exists() or (p / ".git").exists():
            return p
    raise RuntimeError(f"无法定位仓库根（未找到 .docsconfig/.git），start={p}")


SESSION_DRAFT_DIRS = frozenset({"specs", "plans"})


def has_session_drafts(directory: Path) -> bool:
    """仅识别 superpowers 下真实的约定工作稿目录。"""
    return directory.name == "superpowers" and any(
        (directory / name).is_dir() and not (directory / name).is_symlink()
        for name in SESSION_DRAFT_DIRS
    )


def is_session_excluded(path: Path) -> bool:
    """排除固定工作稿子树及纯容器，不依赖 Git，也不猜测文件所有权。"""
    for candidate in (Path(os.path.abspath(path)), path.resolve()):
        parts = candidate.parts
        if ".superpowers" in parts:
            return True
        if any(parent == "superpowers" and child in SESSION_DRAFT_DIRS
               for parent, child in zip(parts, parts[1:])):
            return True
        if candidate.name != "superpowers" or not candidate.is_dir() or candidate.is_symlink():
            continue
        children = list(candidate.iterdir())
        if children and all(
            child.name in SESSION_DRAFT_DIRS and child.is_dir() and not child.is_symlink()
            for child in children
        ):
            return True
    return False


def resolve_bundle_root(path: Path) -> Path:
    """显式入口先核对词法和真实路径，再解析 bundle，避免丢失工作稿别名。"""
    if is_session_excluded(path):
        raise ValueError(f"工作稿路径不能作为 OKF bundle: {path}")
    return path.resolve()


def _bundle_walk(bundle_root: Path):
    """遍历 bundle；跳过会话工作稿、隐藏目录与目录软链。"""
    root = bundle_root.resolve()
    if not root.is_dir() or is_session_excluded(bundle_root):
        return
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not name.startswith(".") and not (Path(current) / name).is_symlink()
            and not is_session_excluded(Path(current) / name)
        )
        for filename in sorted(filenames):
            path = Path(current) / filename
            if filename.endswith(".md") and not is_session_excluded(path):
                yield path


def iter_bundle_markdown_files(bundle_root: Path) -> Iterator[Path]:
    """遍历 bundle Markdown；跳过会话工作稿、隐藏目录与目录软链。"""
    return _bundle_walk(bundle_root)


def iter_bundle_directories(bundle_root: Path) -> Iterator[Path]:
    """遍历 bundle 目录；跳过会话工作稿、隐藏目录与目录软链。"""
    root = bundle_root.resolve()
    if not root.is_dir() or is_session_excluded(bundle_root):
        return
    yield root
    for current, dirnames, _filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if not name.startswith(".") and not (Path(current) / name).is_symlink()
            and not is_session_excluded(Path(current) / name)
        )
        for dirname in dirnames:
            yield Path(current) / dirname


def normalize_section_heading(title: str) -> Optional[str]:
    title = title.strip()
    if title in REQUIRED_SECTIONS:
        return title
    return LEGACY_SECTION_ALIASES.get(title)

HIERARCHY_TO_TYPE: Dict[str, str] = {
    "VC": "Value Chain",
    "BD": "Business Domain",
    "BSD": "Business Subdomain",
    "BSD-L1": "Business Subdomain",
    "BSD-L2": "Business Subdomain",
    "BSD-L3": "Business Subdomain",
    "BC": "Bounded Context",
    "AGG": "Aggregate",
    "AB": "Ability",
    "PL": "Product Line",
    "SLN": "Solution",
    "PD": "Product",
    "PM": "Product Module",
    "FT": "Feature",
    "FR": "Functional Requirement",
    "UC": "Use Case",
    "SYS": "System",
    "APP": "Application",
    "MS": "Microservice",
    "API": "API Endpoint",
    "DS": "Data Store",
    "ENT": "Entity",
    "MDG": "Master Data Domain",
    "MW": "Middleware Binding",
    "CMP": "Component",
    "TS": "Technical Service",
    "CAP": "Business Capability",
    "BL": "Business Line",
    "BS": "Business Service",
    "TPL": "Technical Platform",
    "BP": "Business Process",
    "BSP": "Business Subprocess",
    "BR": "Business Rule",
    "TBL": "Data Table",
}


def _id_prefix(id: str) -> str:
    return id.split("-", 1)[0]


def _parse_scalar(val: str) -> Any:
    val = val.strip()
    if val in ("null", "~", ""):
        return None
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_strip_quotes(x.strip()) for x in inner.split(",") if x.strip()]
    if re.fullmatch(r"[-+]?(?:0|[1-9][0-9_]*)", val):
        return int(val.replace("_", ""))
    if re.fullmatch(r"[-+]?(?:\d[\d_]*(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?", val):
        return float(val.replace("_", ""))
    return _strip_quotes(val)


def _strip_quotes(val: str) -> str:
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        return val[1:-1]
    return val


def _parse_block(block: str) -> Dict[str, Any]:
    meta: Dict[str, Any] = {}
    nested_key: Optional[str] = None
    key_re = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*):(?:\s+(.*))?")
    for line in block.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if "\t" in line[:len(line) - len(line.lstrip())]:
            raise ValueError("frontmatter 禁止使用制表符缩进")
        indent = len(line) - len(line.lstrip(" "))
        match = key_re.fullmatch(line[indent:])
        if not match:
            raise ValueError("frontmatter 仅支持单行标量与单层映射")
        key, val = match.groups()
        if indent == 0:
            if key in meta:
                raise ValueError(f"重复 YAML 字段: {key}")
            if val is None or not val.strip():
                meta[key] = {}
                nested_key = key
            else:
                meta[key] = _parse_scalar(val)
                nested_key = None
            continue
        if indent != 2 or nested_key is None or not isinstance(meta.get(nested_key), dict):
            raise ValueError("frontmatter 仅支持一层、两个空格缩进的嵌套映射")
        nested = meta[nested_key]
        if key in nested:
            raise ValueError(f"重复 YAML 字段: {nested_key}.{key}")
        if val is None or not val.strip():
            raise ValueError("frontmatter 嵌套映射禁止再嵌套")
        nested[key] = _parse_scalar(val)
    return meta


def parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """解析 YAML frontmatter，并把兼容窗口内 Profile v2 展平给旧消费者。"""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    block = m.group(1)
    body = text[m.end():]
    data = _parse_block(block)
    ontology = data.get("ontology")
    if not isinstance(ontology, dict):
        return data, body
    meta = dict(data)
    meta.update(ontology)
    meta["ontology"] = ontology
    full_id = ontology.get("full_id")
    if isinstance(full_id, str) and full_id:
        meta.setdefault("id", full_id.rsplit("/", 1)[-1])
    hierarchy = ontology.get("hierarchy")
    if isinstance(hierarchy, str):
        perspective = hierarchy_to_perspective(hierarchy)
        if perspective:
            meta.setdefault("perspective", perspective)
        first_layer = hierarchy_first_layer(hierarchy, full_id if isinstance(full_id, str) else None)
        if first_layer:
            meta.setdefault("layer_scope", first_layer)
        if hierarchy.startswith("BSD-L") and hierarchy.rsplit("L", 1)[-1].isdigit():
            meta.setdefault("level", int(hierarchy.rsplit("L", 1)[-1]))
    if "tags" not in meta or meta.get("tags") == []:
        compatibility_tags = []
        if isinstance(ontology.get("perspective"), str):
            compatibility_tags.append(ontology["perspective"])
        elif isinstance(hierarchy, str) and hierarchy_to_perspective(hierarchy):
            compatibility_tags.append(hierarchy_to_perspective(hierarchy))
        if isinstance(hierarchy, str):
            compatibility_tags.append(hierarchy)
        meta["tags"] = compatibility_tags
    return meta, body


def format_frontmatter(meta: Dict[str, Any]) -> str:
    """将 meta 序列化为 YAML frontmatter 块（含首尾 ---）。"""
    lines = ["---"]
    for key, val in meta.items():
        lines.append(f"{key}: {_format_yaml_value(val)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def _format_yaml_value(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, list):
        if not val:
            return "[]"
        items = ", ".join(_format_yaml_scalar(x) for x in val)
        return f"[{items}]"
    return _format_yaml_scalar(val)


def _format_yaml_scalar(val: Any) -> str:
    if val is None:
        return "null"
    s = str(val)
    if s == "" or any(c in s for c in ":[]{}#&*!|>'\"%@`"):
        return f'"{s}"'
    return s


def hierarchy_to_type(hierarchy: str) -> str:
    return HIERARCHY_TO_TYPE.get(hierarchy, hierarchy)


HIERARCHY_TO_PERSPECTIVE: Dict[str, str] = {
    "BU": "business",
    "VC": "business",
    "BD": "business",
    "BSD": "business",
    "BSD-L1": "business",
    "BSD-L2": "business",
    "BSD-L3": "business",
    "BC": "business",
    "AGG": "business",
    "AB": "business",
    "CAP": "business",
    "BL": "business",
    "BS": "business",
    "PL": "product",
    "SLN": "application",
    "PD": "product",
    "PM": "product",
    "FT": "product",
    "FR": "product",
    "UC": "product",
    "BP": "product",
    "BSP": "product",
    "BR": "product",
    "SYS": "application",
    "APP": "application",
    "MS": "application",
    "API": "application",
    "MDG": "data",
    "DS": "data",
    "ENT": "data",
    "TBL": "data",
    "TPL": "technical",
    "TS": "technical",
    "MW": "technical",
    "CMP": "technical",
}

# 首次定义层（SSOT：agent/semantics/governance/governance.md「各层聚焦摘要」）
# BSD 分三层：L1 公司、L2 解决方案、L3 系统。判定优先级：ID 后缀（-L2/-L3）> layer_scope > 默认 company。
HIERARCHY_FIRST_LAYER: Dict[str, str] = {
    "VC": "company",
    "BD": "company",
    "CAP": "company",
    "BL": "company",
    "PL": "solution",
    "SLN": "solution",
    "MDG": "solution",
    "TPL": "company",
    "BSD": "system",
    "BSD-L1": "company",
    "BSD-L2": "solution",
    "BSD-L3": "system",
    "BC": "system",
    "AGG": "system",
    "AB": "system",
    "PD": "solution",
    "PM": "system",
    "BP": "solution",
    "BSP": "solution",
    "BS": "solution",
    "FT": "system",
    "FR": "system",
    "UC": "system",
    "BR": "system",
    "SYS": "system",
    "APP": "system",
    "MS": "system",
    "DS": "system",
    "ENT": "system",
    "TS": "solution",
    "API": "application",
    "TBL": "application",
    "MW": "application",
    "CMP": "application",
}


def hierarchy_first_layer(
    hierarchy: str,
    id: Optional[str] = None,
    layer_scope: Optional[str] = None,
) -> Optional[str]:
    if hierarchy == "BSD":
        if id and id.endswith("-L3"):
            return "system"
        if id and id.endswith("-L2"):
            return "solution"
        if layer_scope:
            return layer_scope
        if id:
            return "company"
        return "system"
    return HIERARCHY_FIRST_LAYER.get(hierarchy)


def hierarchy_to_perspective(hierarchy: str) -> Optional[str]:
    return HIERARCHY_TO_PERSPECTIVE.get(hierarchy)


def _require_single_parent(prefix: str, path_parent: Optional[str], role: str) -> str:
    parent = (path_parent or "").strip()
    if not parent or "/" in parent:
        raise ValueError(f"entity_relpath: {prefix} requires path_parent ({role})")
    return parent


_REL_ID_RE = re.compile(r"[A-Z][A-Z0-9]*-[A-Za-z0-9_-]+")


def relation_path_parent(body: str, local_ids: Optional[set] = None) -> Optional[str]:
    """路径父级：同层 `parent` 优先，否则同层 `implements_to`。跨层 ID 不返回。

    local_ids 为本 bundle 已有 id。为 None 时不按层过滤。
    """
    match = re.search(r"^## 关系\s*$", body, re.M)
    if not match:
        return None
    rest = body[match.end() :]
    nxt = re.search(r"^## ", rest, re.M)
    section = rest[: nxt.start()] if nxt else rest

    def pick(verb: str) -> Optional[str]:
        for line in section.splitlines():
            found = re.match(rf"^-\s*{verb}\s*:\s*(.*)$", line.strip())
            if not found:
                continue
            for item in _REL_ID_RE.findall(found.group(1)):
                if local_ids is not None and item not in local_ids:
                    continue
                return item
        return None

    return pick("parent") or pick("implements_to")


# 系统层嵌套：宿主目录要 {父链}/{id}/{id}.md；叶子文件是 {父链}/{id}.md。
# business：L2 目录宿主段计入父链（例 BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/…）
_SYSTEM_HOST_PARENT_PARTS = {"BC": 2, "AGG": 3, "FT": 2, "FR": 3}
_SYSTEM_LEAF_PARENT_PARTS = {"AB": 4, "UC": 4, "BR": 4}


def _system_nested_relpath(
    perspective: str,
    id: str,
    prefix: str,
    path_parent: Optional[str],
) -> str:
    """系统层嵌套实体：path_parent 是父目录链，不是单个锚点名。"""
    host = prefix in _SYSTEM_HOST_PARENT_PARTS
    need = (
        _SYSTEM_HOST_PARENT_PARTS[prefix]
        if host
        else _SYSTEM_LEAF_PARENT_PARTS[prefix]
    )
    parts = [part for part in (path_parent or "").split("/") if part]
    if len(parts) != need:
        raise ValueError(
            f"entity_relpath: system {prefix} requires a parent directory chain of {need}"
        )
    chain = "/".join(parts)
    if host:
        return f"knowledge/{perspective}/{chain}/{id}/{id}.md"
    return f"knowledge/{perspective}/{chain}/{id}.md"


def system_nested_parent_count(prefix: str) -> Optional[int]:
    """系统层该前缀的父目录段数。不需要目录链时返回 None。"""
    if prefix in _SYSTEM_HOST_PARENT_PARTS:
        return _SYSTEM_HOST_PARENT_PARTS[prefix]
    if prefix in _SYSTEM_LEAF_PARENT_PARTS:
        return _SYSTEM_LEAF_PARENT_PARTS[prefix]
    return None


# 只要一个父目录、且不在系统嵌套表里的前缀
_SINGLE_PARENT_COUNT = {
    ("company", "BSD"): 1,
    ("company", "CAP"): 1,
    ("system", "PM"): 1,
    ("system", "ENT"): 2,  # MDG host / DS
    ("system", "APP"): 1,
    ("system", "MS"): 2,
    ("system", "BSD"): 1,  # L3 落盘需 L2 目录宿主 id
    ("system", "DS"): 1,  # MDG 目录宿主 id
    ("solution", "BSD"): 1,  # 已核实 L1 宿主；旧目录可保留原名
    ("solution", "PD"): 1,  # PL 实体目录宿主 id
    ("application", "API"): 2,
    ("application", "TBL"): 1,
    ("application", "CMP"): 1,
}


def relpath_parent_count(prefix: str, bundle: str) -> Optional[int]:
    """该层落盘所需的父目录段数。不需要父目录时返回 None。"""
    if bundle == "system":
        nested = system_nested_parent_count(prefix)
        if nested:
            return nested
    return _SINGLE_PARENT_COUNT.get((bundle, prefix))


def entity_relpath(
    perspective: str,
    id: str,
    path_parent: Optional[str] = None,
    bundle: str = "application",
) -> str:
    """相对 bundle 根的 concept 路径。

    path_parent 来自已核实关系或既有宿主目录，不读 frontmatter。
    solution/BSD-L2 新建时显式传 L1 parent，落在 business/{L1}/{ID}/；不从子 ID 猜宿主。
    请求的 bundle 必须是该 ID 的首次定义层，否则拒绝落路径。
    叶子文件缺父级时拒绝，不用 EXAMPLE 锚点回退。
    """
    prefix = _id_prefix(id)
    layer = hierarchy_first_layer(prefix, id)
    if prefix == "BSD" and layer == "company":
        # 无层级后缀的 BSD 可在当前目标层由 frontmatter layer_scope 补充判定；
        # 显式 -L2/-L3 仍以 ID 后缀为准，不能被目标目录覆盖。
        layer = bundle
    if layer != bundle:
        raise ValueError(f"entity_relpath: {bundle} does not land {prefix} files")
    if bundle == "company":
        if perspective == "business" and prefix == "VC":
            return f"knowledge/business/{id}/{id}.md"
        if perspective == "business" and prefix == "BD":
            return f"knowledge/business/BD/{id}/{id}.md"
        if perspective == "business" and prefix == "BL":
            return f"knowledge/business/BL/{id}.md"
        if perspective == "business" and prefix == "BSD":
            bd = _require_single_parent(prefix, path_parent, "BD id")
            return f"knowledge/business/BD/{bd}/{id}.md"
        if perspective == "business" and prefix == "CAP":
            vc = _require_single_parent(prefix, path_parent, "VC id")
            return f"knowledge/business/{vc}/CAP/{id}.md"
        if perspective == "technical" and prefix == "TPL":
            return f"knowledge/technical/TPL/{id}.md"
        raise ValueError(f"entity_relpath: company does not land {prefix} files")

    if bundle == "system":
        if perspective == "business" and prefix == "BSD":
            # 系统层只落 L3 实体（层判定已由上一步 bundle 校验保证）；L2 仅目录宿主。
            host = _require_single_parent(prefix, path_parent, "BSD-L2 host id")
            return f"knowledge/business/{host}/{id}/{id}.md"
        if perspective == "product" and prefix == "PM":
            pd = _require_single_parent(prefix, path_parent, "PD id")
            return f"knowledge/product/{pd}/{id}/{id}.md"
        if perspective == "application" and prefix == "SYS":
            return f"knowledge/application/{id}/{id}.md"
        if perspective == "application" and prefix == "APP":
            parent = _require_single_parent(prefix, path_parent, "SYS id")
            return f"knowledge/application/{parent}/{id}/{id}.md"
        if perspective == "application" and prefix == "MS":
            parts = [part for part in (path_parent or "").split("/") if part]
            if len(parts) != 2:
                raise ValueError(
                    "entity_relpath: system MS requires path_parent (SYS/APP)"
                )
            chain = "/".join(parts)
            return f"knowledge/application/{chain}/{id}/{id}.md"
        if perspective == "business" and prefix in (
            _SYSTEM_HOST_PARENT_PARTS.keys() | _SYSTEM_LEAF_PARENT_PARTS.keys()
        ):
            return _system_nested_relpath(perspective, id, prefix, path_parent)
        if perspective == "product" and prefix in (
            _SYSTEM_HOST_PARENT_PARTS.keys() | _SYSTEM_LEAF_PARENT_PARTS.keys()
        ):
            return _system_nested_relpath(perspective, id, prefix, path_parent)
        if perspective == "data" and prefix == "DS":
            host = _require_single_parent(prefix, path_parent, "MDG host id")
            return f"knowledge/data/{host}/{id}/{id}.md"
        if perspective == "data" and prefix == "ENT":
            parts = [part for part in (path_parent or "").split("/") if part]
            if len(parts) != 2:
                raise ValueError(
                    "entity_relpath: system ENT requires path_parent (MDG/DS)"
                )
            chain = "/".join(parts)
            return f"knowledge/data/{chain}/{id}.md"
        raise ValueError(f"entity_relpath: system does not land {prefix} files")

    if bundle == "solution":
        if perspective == "business" and prefix == "BSD":
            l1 = _require_single_parent(prefix, path_parent, "BSD-L1 host id")
            if (
                not re.fullmatch(r"BSD-[A-Za-z0-9_-]+", l1)
                or hierarchy_first_layer("BSD", l1) != "company"
            ):
                raise ValueError("entity_relpath: solution BSD requires a BSD-L1 host id")
            return f"knowledge/business/{l1}/{id}/{id}.md"
        if perspective == "product" and prefix == "PL":
            return f"knowledge/product/{id}/{id}.md"
        if perspective == "product" and prefix == "PD":
            pl = _require_single_parent(prefix, path_parent, "PL id")
            return f"knowledge/product/{pl}/{id}.md"
        if perspective == "product" and prefix in ("BP", "BSP"):
            return f"knowledge/product/BP/{id}.md"
        if perspective == "business" and prefix == "BS":
            return f"knowledge/business/BS/{id}.md"
        if perspective == "application" and prefix == "SLN":
            return f"knowledge/application/{id}.md"
        if perspective == "data" and prefix == "MDG":
            return f"knowledge/data/{id}.md"
        if perspective == "technical" and prefix == "TS":
            return f"knowledge/technical/TS/{id}.md"
        raise ValueError(f"entity_relpath: solution does not land {prefix} files")

    if perspective == "application" and prefix == "API":
        parts = (path_parent or "").split("/")
        if len(parts) != 2 or not re.fullmatch(r"APP-[A-Za-z0-9_-]+", parts[0]) or not re.fullmatch(r"MS-[A-Za-z0-9_-]+", parts[1]):
            raise ValueError("entity_relpath: application API requires verified APP/MS path_parent")
        return f"knowledge/application/{path_parent}/{id}/{id}.md"
    if perspective == "data" and prefix == "TBL":
        parent = _require_single_parent(prefix, path_parent, "ENT id")
        return f"knowledge/data/{parent}/{id}.md"
    if perspective == "technical" and prefix == "MW":
        return f"knowledge/technical/{id}/{id}.md"
    if perspective == "technical" and prefix == "CMP":
        parent = _require_single_parent(prefix, path_parent, "MW id")
        return f"knowledge/technical/{parent}/{id}.md"
    raise ValueError(f"entity_relpath: application does not land {prefix} files")


def to_bundle_link(relpath: str) -> str:
    if not relpath.startswith("/"):
        return "/" + relpath.lstrip("/")
    return relpath


def is_concept_file(path: Path) -> bool:
    return path.suffix == ".md" and path.name not in OKF_RESERVED_NAMES


def scan_concepts(bundle_root: Path) -> Iterator[Path]:
    """遍历 bundle 下所有 concept 文件路径（相对 bundle_root 的绝对 Path）。"""
    for path in iter_bundle_markdown_files(bundle_root):
        if is_concept_file(path):
            yield path

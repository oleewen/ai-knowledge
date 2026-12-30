"""Federation link paths and cross-layer HTTP helpers.

The knowledge-links manifest remains the source of parent/child relationships.
This module validates paths, derives repository web bases, and maps links back
to canonical entity paths without depending on a skill package.
"""
from __future__ import annotations

import errno
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple
from urllib.parse import quote, unquote, urlparse

from . import document

LINKS_FILENAME = "knowledge-links.yaml"
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
KNOWN_BLOB: Dict[str, str] = {
    "github.com": "/blob/{ref}/",
    "www.github.com": "/blob/{ref}/",
    "gitlab.com": "/-/blob/{ref}/",
    "www.gitlab.com": "/-/blob/{ref}/",
    "gitee.com": "/blob/{ref}/",
    "www.gitee.com": "/blob/{ref}/",
    "git.ztosys.com": "/-/blob/{ref}/",
}


@dataclass(frozen=True)
class Parent:
    knowledge_type: str
    repository: str
    path: str
    doc_dir: str
    ref: str = "main"
    parent_name: str = ""
    parent_label: str = ""
    owner_doc_root: Optional[Path] = None
    resolved_root: Optional[Path] = None

    def expanded_path(self) -> Path:
        if self.owner_doc_root is None:
            raise ValueError("parent 缺少所属知识库配置上下文")
        return resolve_link_path(self.owner_doc_root, self.path)

    def local_doc_root(self) -> Path:
        if self.resolved_root is not None:
            return Path(self.resolved_root)
        base = self.expanded_path()
        doc_dir = (self.doc_dir or "").strip()
        if doc_dir in ("", "."):
            return base
        return base / doc_dir


def _yaml_scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def config_values(path: Path) -> Dict[str, str]:
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"缺少配置文件: {path}")
    values: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Z_]+)=(.*)$", line.strip())
        if match:
            values[match.group(1)] = _yaml_scalar(match.group(2))
    return values


def _config_values(path: Path) -> Dict[str, str]:
    return config_values(path)


def workspace_for(doc_root: Path) -> Path:
    start = Path(doc_root).resolve()
    owner = next((p for p in (start, *start.parents) if (p / ".docsconfig").is_file()), None)
    if owner is None:
        raise ValueError(f"缺少所属库 .docsconfig: {doc_root}")
    config = config_values(owner / ".docsconfig")
    root = config.get("AGENT_ROOT", "")
    directory = config.get("AGENT_DIR", "")
    if not root or not directory:
        raise ValueError(f".docsconfig 缺少 AGENT_ROOT / AGENT_DIR: {owner}")
    agent_root = Path(root).expanduser()
    if not agent_root.is_absolute() or Path(directory).is_absolute():
        raise ValueError("AGENT_ROOT 必须是绝对路径或 ~/ 路径，AGENT_DIR 必须是相对路径")
    configs = agent_root / directory / "configs"
    workspace = config_values(configs).get("WORK_SPACE", "")
    if not workspace:
        raise ValueError(f"配置缺少 WORK_SPACE: {configs}")
    base = Path(workspace).expanduser()
    if not base.is_absolute():
        raise ValueError(f"WORK_SPACE 必须是绝对路径或 ~/ 路径: {configs}")
    return base.resolve()


def _resolve_allow_missing(path: Path, active_links=frozenset()) -> Path:
    resolved = Path(path.anchor)
    for part in path.parts[1:]:
        if part == "..":
            resolved = resolved.parent
            continue
        candidate = resolved / part
        try:
            mode = candidate.lstat().st_mode
        except FileNotFoundError:
            resolved = candidate
            continue
        if stat.S_ISLNK(mode):
            if candidate in active_links:
                raise OSError(errno.ELOOP, "Symlink loop", str(candidate))
            link = Path(os.readlink(candidate))
            target = link if link.is_absolute() else resolved / link
            resolved = _resolve_allow_missing(target, active_links | {candidate})
        else:
            resolved = candidate
    return resolved


def resolve_link_path(doc_root: Path, value: str, *, writing: bool = False) -> Path:
    workspace = workspace_for(doc_root)
    token = "${WORK_SPACE}"
    if value == token:
        target = workspace
    elif value.startswith(token + "/"):
        target = workspace / value[len(token):].lstrip("/")
    elif writing and (value.startswith("/") or value.startswith("~/")):
        target = Path(value).expanduser()
    else:
        raise ValueError(f"knowledge-links path 必须使用 ${{WORK_SPACE}} 占位符: {value!r}")
    resolved = _resolve_allow_missing(target)
    if not resolved.is_relative_to(workspace):
        raise ValueError(f"knowledge-links path 越出 WORK_SPACE: {value!r}")
    return resolved


def links_yaml_path(doc_root: Path) -> Path:
    return Path(doc_root) / LINKS_FILENAME


def _parse_link_entries(text: str) -> List[Dict[str, str]]:
    from .federation import parse_entries

    return parse_entries(text)


def _read_knowledge_type(root: Path) -> str:
    cfg = root / ".docsconfig"
    if not cfg.is_file():
        return ""
    return config_values(cfg).get("KNOWLEDGE_TYPE", "")


_PARENT_LAYER = {
    "application": "system",
    "system": "business",
    "business": "enterprise",
}


def _parent_layer(doc_root: Path, parent_path: str) -> str:
    expanded = resolve_link_path(doc_root, parent_path)
    if expanded.is_dir():
        configured = _read_knowledge_type(expanded)
        if configured:
            return configured
    start = Path(doc_root).resolve()
    for base in (start, *start.parents):
        if (base / ".docsconfig").is_file():
            return _PARENT_LAYER.get(_read_knowledge_type(base), "")
    return ""


def _new_parent(doc_root: Path) -> Optional[Parent]:
    root = Path(doc_root).resolve()
    meta_path = root / "knowledge.yaml"
    if not meta_path.is_file() or meta_path.is_symlink():
        return None
    try:
        import yaml
        meta = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(meta, dict) or meta.get("schemaVersion") != "1.0.0":
        return None
    parent_ref = meta.get("parent")
    if not isinstance(parent_ref, dict):
        return None
    repository = parent_ref.get("repository")
    directory = parent_ref.get("directory")
    identity = parent_ref.get("id")
    if not all(isinstance(item, str) and item for item in (repository, directory, identity)):
        return None
    try:
        from modules.knowledge.distribution import lifecycle
        from modules.knowledge.federation import relationships
    except ImportError:
        return None
    try:
        status = relationships.parent_status(root)
        if not status.get("effective") or not status.get("root"):
            return None
        target_root = Path(status["root"])
        target_meta = lifecycle.read_metadata(target_root)
    except (ValueError, OSError, RuntimeError):
        return None
    if target_meta.get("id") != identity:
        return None
    layer_order = ("enterprise", "business", "system", "application")
    layer = meta.get("layer")
    if layer not in layer_order or layer_order.index(layer) == 0:
        return None
    expected = layer_order[layer_order.index(layer) - 1]
    if target_meta.get("layer") != expected:
        return None
    doc_dir = "" if directory == "." else directory
    name = str(target_meta.get("name") or "")
    return Parent(
        knowledge_type=expected,
        repository=repository,
        path="",
        doc_dir=doc_dir,
        ref="main",
        parent_name=name,
        parent_label=name,
        owner_doc_root=root,
        resolved_root=target_root,
    )


def load_parent(doc_root: Path) -> Optional[Parent]:
    if (Path(doc_root) / "knowledge.yaml").is_file():
        return _new_parent(doc_root)
    path = links_yaml_path(doc_root)
    if not path.is_file():
        return None
    entries = _parse_link_entries(path.read_text(encoding="utf-8"))
    for entry in entries:
        if entry.get("type") != "parent":
            continue
        repository = (entry.get("repository") or "").strip()
        stored_path = (entry.get("path") or "").strip()
        doc_dir = (entry.get("dir") or "").strip()
        parent_name = (entry.get("name") or "").strip()
        parent_label = (entry.get("label") or "").strip() or parent_name
        if not stored_path or not doc_dir or not parent_name:
            return None
        knowledge_type = _parent_layer(doc_root, stored_path)
        if not knowledge_type:
            return None
        return Parent(
            knowledge_type=knowledge_type,
            repository=repository,
            path=stored_path,
            doc_dir=doc_dir,
            ref="main",
            parent_name=parent_name,
            parent_label=parent_label,
            owner_doc_root=Path(doc_root).resolve(),
        )
    return None


def https_repo_home(repository: str) -> Optional[str]:
    raw = (repository or "").strip()
    if not raw:
        return None
    if raw.startswith("git@"):
        rest = raw[4:]
        if ":" not in rest:
            return None
        host, path = rest.split(":", 1)
        path = path.removesuffix(".git")
        return f"https://{host}/{path}"
    if raw.startswith("ssh://"):
        parsed = urlparse(raw)
        host = parsed.hostname or ""
        path = (parsed.path or "").lstrip("/").removesuffix(".git")
        if not host or not path:
            return None
        return f"https://{host}/{path}"
    if raw.startswith("http://") or raw.startswith("https://"):
        parsed = urlparse(raw)
        host = parsed.netloc
        path = (parsed.path or "").removesuffix(".git").rstrip("/")
        if not host:
            return None
        scheme = "https" if parsed.scheme == "http" else parsed.scheme
        return f"{scheme}://{host}{path}"
    return None


def blob_infix(host: str, ref: str) -> Optional[str]:
    template = KNOWN_BLOB.get(host.lower())
    return template.format(ref=ref) if template else None


def parent_web_base(parent: Parent) -> Optional[str]:
    home = https_repo_home(parent.repository)
    if not home:
        return None
    host = urlparse(home).hostname or ""
    infix = blob_infix(host, parent.ref)
    if not infix:
        return None
    doc_dir = (parent.doc_dir or "").strip()
    if doc_dir in ("", "."):
        return f"{home}{infix}".rstrip("/")
    return f"{home}{infix}{doc_dir}".rstrip("/")


def web_base_from_repo(repository: str, doc_dir: str, *, ref: str = "main") -> Optional[str]:
    return parent_web_base(
        Parent(knowledge_type="", repository=repository or "", path=".", doc_dir=doc_dir, ref=ref)
    )


def walk_parents(start_doc_root: Path) -> Iterator[Parent]:
    seen: set[str] = set()
    current = load_parent(start_doc_root)
    while current is not None:
        key = str(current.local_doc_root().resolve())
        if key in seen:
            return
        seen.add(key)
        yield current
        nxt = current.local_doc_root()
        if not nxt.is_dir():
            return
        current = load_parent(nxt)


def parent_for_layer(start_doc_root: Path, knowledge_type: str) -> Optional[Parent]:
    return next(
        (parent for parent in walk_parents(start_doc_root) if parent.knowledge_type == knowledge_type),
        None,
    )


def collect_web_bases(start_doc_root: Path) -> List[Tuple[Parent, str]]:
    return [
        (parent, web_base)
        for parent in walk_parents(start_doc_root)
        if (web_base := parent_web_base(parent))
    ]


def _index_concepts(doc_root: Path, *, unique_id: Optional[str] = None) -> Dict[str, Tuple[Path, str]]:
    from collections import defaultdict
    from .federation import for_bundle

    world = for_bundle(doc_root)
    found: Dict[str, Tuple[Path, str]] = {}
    local: dict[str, list[Tuple[Path, str]]] = defaultdict(list)
    for path in document.iter_bundle_markdown_files(Path(doc_root) / "knowledge"):
        if path.is_symlink() or not document.is_concept_file(path):
            continue
        metadata, body = document.parse_frontmatter(path.read_text(encoding="utf-8"))
        identity = str(metadata.get("id") or path.stem)
        local[identity].append((path, body))
    for identity, rows in local.items():
        if len(rows) > 1 and identity == unique_id:
            raise ValueError(f"实体 {identity} 存在重复落点: {[str(row[0]) for row in rows]}")
        if identity.split("-")[0] not in ("MS", "AS", "API") and len(rows) == 1:
            found[identity] = rows[0]
    for identity, rows in world.catalog.full.items():
        local_rows = [row for row in rows if row["root"] == Path(doc_root).resolve()]
        if len(local_rows) != 1:
            if identity == unique_id:
                raise ValueError(f"完整身份 {identity} 存在重复落点")
            continue
        row = local_rows[0]
        found[identity] = (row["path"], row["body"])
        if len(world.catalog.local[row["id"]]) == 1:
            found[row["id"]] = (row["path"], row["body"])
    return found


def _disk_parent_chain(
    doc_root: Path,
    file_path: Path,
    perspective: str,
    entity_id: str,
    need: int,
) -> Optional[str]:
    perspective_root = Path(doc_root) / "knowledge" / perspective
    try:
        relative = file_path.parent.relative_to(perspective_root)
    except ValueError:
        return None
    parts = [part for part in relative.parts if part and part != "."]
    if parts and parts[-1] == entity_id:
        parts = parts[:-1]
    return "/".join(parts) if len(parts) == need else None


def directory_chain_for_entity(
    doc_root: Path,
    entity_id: str,
    perspective: str,
    need: int,
) -> Optional[str]:
    by_id = _index_concepts(doc_root, unique_id=entity_id)
    if entity_id not in by_id:
        return None
    file_path = by_id[entity_id][0]
    local_ids = set(by_id)
    ancestors: List[str] = []
    seen = {entity_id}
    current = entity_id
    while len(ancestors) < need:
        parent_id = document.relation_path_parent(by_id[current][1], local_ids)
        if not parent_id or parent_id in seen or parent_id not in by_id:
            break
        seen.add(parent_id)
        ancestors.append(parent_id)
        current = parent_id
    if len(ancestors) == need:
        return "/".join(reversed(ancestors))
    if ancestors:
        parent_path = by_id[ancestors[0]][0]
        perspective_root = Path(doc_root) / "knowledge" / perspective
        try:
            relative = parent_path.parent.relative_to(perspective_root).as_posix()
        except ValueError:
            relative = ""
        parts = [part for part in relative.split("/") if part and part != "."]
        if len(parts) == need:
            return "/".join(parts)
    return _disk_parent_chain(doc_root, file_path, perspective, entity_id, need)


def cross_layer_href(
    start_doc_root: Path,
    id: str,
    *,
    path_parent: Optional[str] = None,
    hierarchy: Optional[str] = None,
) -> Optional[str]:
    code = hierarchy or id.rsplit("/", 1)[-1].split("-", 1)[0]
    layer = document.hierarchy_first_layer(code, id)
    perspective = document.hierarchy_to_perspective(code)
    if not layer or not perspective:
        return None
    parent = parent_for_layer(start_doc_root, layer)
    if parent is None:
        return None
    web_base = parent_web_base(parent)
    if not web_base:
        return None
    if code in ("APP", "MS", "AS", "API"):
        local = parent.local_doc_root()
        if not local.is_dir():
            return None
        from .federation import for_bundle

        world = for_bundle(local, parent.knowledge_type)
        row, status, evidence = world.catalog.resolve(id)
        if status != "PASS":
            raise ValueError(evidence)
        if row["root"] != local.resolve():
            raise ValueError("完整身份不在目标层登记库")
        return web_base + "/" + quote(row["path"].relative_to(local).as_posix(), safe="/")
    chain = path_parent
    local = parent.local_doc_root()
    need = document.relpath_parent_count(code, layer)
    if need:
        given = [part for part in (path_parent or "").split("/") if part]
        if len(given) == need:
            chain = "/".join(given)
        elif local.is_dir():
            chain = directory_chain_for_entity(local, id, perspective, need)
        else:
            return None
    try:
        relative = document.entity_relpath(perspective, id, path_parent=chain, bundle=layer)
    except ValueError:
        return None
    if layer == "enterprise" and code in {"VC", "VS", "BI", "EC"} and local.is_dir():
        record = _index_concepts(local, unique_id=id).get(id)
        if record:
            actual = record[0].relative_to(local).as_posix()
            if document.legacy_enterprise_path(actual, id, layer):
                relative = actual
    return f"{web_base}/{relative}"


def iter_knowledge_md(doc_root: Path) -> Iterator[Path]:
    root = Path(doc_root) / "knowledge"
    if root.is_dir():
        yield from sorted(root.rglob("*.md"))


def rewrite_web_base(
    doc_root: Path,
    old_web_base: str,
    new_web_base: Optional[str],
    *,
    dry_run: bool = False,
) -> int:
    if not old_web_base:
        return 0
    changed = 0
    for path in iter_knowledge_md(doc_root):
        text = path.read_text(encoding="utf-8")
        if old_web_base not in text:
            continue
        updated, count = _rewrite_text(text, old_web_base, new_web_base)
        if count:
            changed += 1
            if not dry_run:
                path.write_text(updated, encoding="utf-8")
    return changed


def _rewrite_text(text: str, old_web_base: str, new_web_base: Optional[str]) -> Tuple[str, int]:
    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal count
        label, url = match.group(1), match.group(2)
        if not (url == old_web_base or url.startswith(old_web_base + "/")):
            return match.group(0)
        count += 1
        if new_web_base:
            return f"[{label}]({new_web_base}{url[len(old_web_base):]})"
        return label

    return MD_LINK_RE.sub(replace, text), count


def expected_relpath_for_url(parent: Parent, url: str, web_base: str) -> Optional[str]:
    if not (url == web_base or url.startswith(web_base + "/")):
        return None
    return url[len(web_base):].lstrip("/") or None


def validate_http_href(start_doc_root: Path, href: str) -> Optional[str]:
    if not (href.startswith("http://") or href.startswith("https://")):
        return None
    bases = collect_web_bases(start_doc_root)
    if not bases:
        return (
            "跨层 HTTP 但缺少 knowledge-links.yaml 中 type: parent 或已生效 knowledge.yaml parent"
            "（或无法从 repository 推导已知托管的 HTTP 前缀）"
        )
    matched: Optional[Tuple[Parent, str]] = None
    for parent, web_base in bases:
        if href == web_base or href.startswith(web_base + "/"):
            matched = (parent, web_base)
            break
    if matched is None:
        allowed = ", ".join(web_base for _, web_base in bases)
        return f"跨层 HTTP 前缀不匹配（允许 web_base: {allowed}）"
    parent, web_base = matched
    relative = expected_relpath_for_url(parent, href, web_base)
    if not relative or not relative.startswith("knowledge/"):
        return f"跨层 HTTP 缺少目标层 knowledge 相对路径: {href}"
    name = Path(relative).name
    if not name.endswith(".md"):
        return f"跨层 HTTP 未指向 .md: {href}"
    identity = name[:-3]
    prefix = identity.split("-", 1)[0]
    perspective = document.hierarchy_to_perspective(prefix)
    if not perspective:
        return f"跨层 HTTP 无法识别实体 ID: {identity}"
    local_root = parent.local_doc_root()
    if prefix in ("APP", "MS", "AS", "API"):
        target = (local_root / unquote(relative)).resolve()
        if local_root.resolve() not in target.parents:
            return "跨层 HTTP 路径越界"
        if local_root.is_dir():
            from .federation import for_bundle

            world = for_bundle(local_root, parent.knowledge_type)
            row = next((item for item in world.records if item["path"] == target), None)
            if row is None:
                return f"本机上级文件不存在: {target}"
            if row["identity_status"] != "PASS":
                return row["identity_evidence"]
            if row["id"] in world.catalog.duplicates():
                return "完整身份多个 SSOT"
        return None
    need = document.relpath_parent_count(prefix, parent.knowledge_type)
    chain = None
    if need and local_root.is_dir():
        try:
            chain = directory_chain_for_entity(local_root, identity, perspective, need)
        except ValueError as exc:
            return str(exc)
        if not chain:
            return f"跨层 HTTP 路径不足：{identity} 缺少父目录链"
    elif need and parent.knowledge_type == "business" and prefix == "BSD":
        parts = relative.split("/")
        if len(parts) != 5 or parts[:2] != ["knowledge", "business"] or parts[-2] != identity:
            return f"跨层 HTTP 路径不足：{identity} 需要 L1 宿主及实体目录"
        chain = parts[2]
    try:
        expected = document.entity_relpath(
            perspective,
            identity,
            path_parent=chain,
            bundle=parent.knowledge_type,
        )
    except ValueError as exc:
        if parent.knowledge_type == "business" and prefix == "BSD":
            return f"跨层 HTTP 路径无效：{exc}"
        expected = None
    if (expected and relative != expected
            and not document.legacy_enterprise_path(relative, identity, parent.knowledge_type)):
        return f"跨层 HTTP 路径与目标层 entity_relpath 不一致: 得 {relative} 期望 {expected}"
    if local_root.is_dir() and not (local_root / relative).is_file():
        return f"本机上级文件不存在: {local_root / relative}"
    return None

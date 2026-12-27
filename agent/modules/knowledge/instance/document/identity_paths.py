"""Public identity, runtime UUIDv5 keys, and Profile v2 path mapping."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from modules.knowledge.instance.document import markdown as document
from modules.knowledge.instance.identity import (
    EntityIdentity,
    _schema,
    entity_iri,
    node_key,
    perspective_and_layer as _perspective_and_layer,
)
from modules.knowledge.ontology.model.profile import OntologyProfile


class _IdentityConflict(ValueError):
    """Known layer or host contradicts the profile."""


def _relative_parts(path) -> tuple[str, ...]:
    parts = Path(path).parts
    if 'knowledge' in parts:
        return tuple(parts[parts.index('knowledge'):])
    return tuple(parts)


def _relative_path(path) -> Path:
    return Path(*_relative_parts(path))


def _base_hierarchy(hierarchy: str) -> str:
    return hierarchy.split('-', 1)[0]


def _required_parent_count(profile: OntologyProfile, layer: str) -> Optional[int]:
    return document.relpath_parent_count(_base_hierarchy(profile.hierarchy), layer)


def _derive_parent_from_actual(profile: OntologyProfile, layer: str, path) -> Optional[str]:
    parts = _relative_parts(path)
    perspective, _ = _perspective_and_layer(profile.hierarchy)
    if len(parts) < 3 or parts[0] != 'knowledge' or parts[1] != perspective:
        raise ValueError('路径缺少 knowledge/视角 上下文')
    tail = list(parts[2:])
    count = _required_parent_count(profile, layer)
    if not count:
        return None
    if profile.hierarchy.startswith('BSD-L') and layer == 'enterprise':
        if len(tail) < 3 or tail[0] != 'BD':
            raise ValueError('BSD-L1 路径缺少 BD 宿主上下文')
        return tail[1]
    local = profile.local_id
    local_dir = len(tail) >= 2 and tail[-2] == local and tail[-1] == f'{local}.md'
    minimum = count + (2 if local_dir else 1)
    if len(tail) < minimum:
        raise ValueError(f'{profile.hierarchy} 路径缺少 {count} 段宿主上下文')
    return '/'.join(tail[:count])


def expected_relpath(profile: OntologyProfile, layer: str, path_parent: Optional[str] = None) -> Path:
    """Return a canonical path only when every required host segment is explicit."""
    perspective, first_layer = _perspective_and_layer(profile.hierarchy)
    if layer != first_layer:
        raise _IdentityConflict(f'{profile.hierarchy} 首次定义层应为 {first_layer}，不能落到 {layer}')
    count = _required_parent_count(profile, layer)
    if count:
        if path_parent is None and profile.hierarchy in ('AS', 'API'):
            path_parent = '/'.join(profile.id.split('/')[:2])
        if path_parent is None:
            raise ValueError(f'{profile.hierarchy} 需要已核实宿主上下文，不能构造规范路径')
        if len(Path(path_parent).parts) != count:
            raise ValueError(f'{profile.hierarchy} 需要 {count} 段宿主上下文')
    elif path_parent is not None:
        raise ValueError(f'{profile.hierarchy} 不接受路径宿主上下文')
    conflict = _host_conflict(profile, path_parent)
    if conflict:
        raise _IdentityConflict(conflict)
    return Path(document.entity_relpath(
        perspective,
        profile.local_id,
        path_parent=path_parent,
        bundle=layer,
    ))


def _host_conflict(profile: OntologyProfile, path_parent: Optional[str]) -> Optional[str]:
    if profile.hierarchy in ('AS', 'API') and path_parent is not None:
        expected = '/'.join(profile.id.split('/')[:2])
        if path_parent != expected:
            return f'{profile.hierarchy} 路径宿主 {path_parent} 与 id 宿主 {expected} 不一致'
    if profile.hierarchy == 'MS' and path_parent is not None:
        expected_app = profile.id.split('/')[0]
        actual_app = path_parent.rsplit('/', 1)[-1]
        if actual_app != expected_app:
            return f'MS 路径 APP 宿主 {actual_app} 与 id 宿主 {expected_app} 不一致'
    return None


def resolve_entity_identity(profile: OntologyProfile, layer: str, path) -> EntityIdentity:
    """Resolve a profile without inventing host context absent from the path."""
    actual = Path(path)
    relative = _relative_path(actual)
    perspective, _ = _perspective_and_layer(profile.hierarchy)
    namespace = _schema()['namespace']['uuid5_namespace']
    key = node_key(profile.id, namespace)
    canonical = None
    path_parent = None
    try:
        path_parent = _derive_parent_from_actual(profile, layer, relative)
        canonical = expected_relpath(profile, layer, path_parent=path_parent)
        if document.legacy_enterprise_path(relative.as_posix(), profile.id, layer):
            status = 'PASS'
            evidence = f'兼容历史路径，目标为 {canonical}'
        elif relative == canonical:
            status = 'PASS'
            evidence = 'id 与规范路径一致'
        else:
            status = 'UNVERIFIED'
            evidence = f'完整身份宿主未核实或路径不一致；规范路径为 {canonical.as_posix()}'
    except _IdentityConflict as exc:
        status = 'FAIL'
        evidence = str(exc)
    except (ValueError, RuntimeError) as exc:
        status = 'UNVERIFIED'
        evidence = str(exc)
    return EntityIdentity(
        id=profile.id,
        local_id=profile.local_id,
        node_key=key,
        iri=entity_iri(profile.id, namespace),
        path=relative,
        layer=layer,
        hierarchy=profile.hierarchy,
        perspective=perspective,
        status=status,
        evidence=evidence,
    )

"""Profile v2 parsing and rendering from the ontology machine-schema SSOT."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Optional

from modules.knowledge.ontology.model import frontmatter

_ONTOLOGY_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = _ONTOLOGY_ROOT / 'model' / 'schemas' / 'schema.json'
_TIMESTAMP_RE = re.compile(
    r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$'
)
_SEGMENT_RE = re.compile(r'^[A-Z][A-Z0-9]*-[A-Za-z0-9_][A-Za-z0-9_-]*$')



@dataclass
class OntologyProfile:
    """Validated entity metadata. Runtime keys are deliberately not persisted."""

    id: str
    type: str
    title: str
    description: str
    timestamp: str
    hierarchy: str
    version: Optional[int] = None
    tags: list[str] = field(default_factory=list)
    legacy: bool = False
    legacy_id: Optional[str] = None
    perspective: Optional[str] = None
    layer_scope: Optional[str] = None
    level: Optional[int] = None
    runtime_version: Optional[str] = None
    configuration_source: Optional[str] = None
    deployment: Optional[str] = None
    quality_requirements: Optional[str] = None
    monitoring: Optional[str] = None
    alerting: Optional[str] = None
    diagnosis: Optional[str] = None
    rollback: Optional[str] = None
    recovery: Optional[str] = None
    migration: Optional[str] = None
    credential_ref: Optional[str] = None
    evidence_status: Optional[str] = None
    steps: list[dict[str, Any]] = field(default_factory=list)
    bsp_refs: list[str] = field(default_factory=list)
    main_bp: Optional[str] = None
    kind: Optional[str] = None
    trigger: Optional[str] = None
    condition: Optional[str] = None
    outcome: Optional[str] = None
    target: Optional[str] = None
    dc: Optional[str] = None
    actor: Optional[str] = None
    mode: Optional[str] = None
    role: Optional[str] = None
    bo_actions: list[Any] = field(default_factory=list)
    relations: list[Any] = field(default_factory=list)
    events: list[Any] = field(default_factory=list)
    triggers: list[Any] = field(default_factory=list)
    behaviors: list[Any] = field(default_factory=list)
    conditions: list[Any] = field(default_factory=list)
    candidate_pd: list[Any] = field(default_factory=list)
    selected_pd: list[Any] = field(default_factory=list)
    actual_products: list[Any] = field(default_factory=list)
    data_owner: Optional[str] = None
    physical_tables: list[Any] = field(default_factory=list)
    physical_structures: list[Any] = field(default_factory=list)
    external_storage: Optional[str] = None
    exemption_reason: Optional[str] = None
    projection_kind: Optional[str] = None
    source_ref: Optional[str] = None
    aggregate: Optional[str] = None
    de: Optional[str] = None
    vo: Optional[str] = None
    permissions: list[Any] = field(default_factory=list)
    authorization_scope: Optional[str] = None
    entry_type: Optional[str] = None
    side_effects: list[Any] = field(default_factory=list)
    client_only: Optional[bool] = None
    sc_ref: Optional[str] = None
    primary_sc: Optional[str] = None
    supporting_sc: list[Any] = field(default_factory=list)
    primary_ms: Optional[str] = None
    primary_ac: Optional[str] = None
    orchestrated_ab: list[Any] = field(default_factory=list)
    event_contract: list[Any] = field(default_factory=list)
    consumers: list[Any] = field(default_factory=list)
    external_dependency: list[Any] = field(default_factory=list)
    evidence_scope: Optional[str] = None
    protocol: Optional[str] = None
    auth: Optional[str] = None
    validation: Optional[str] = None
    response: Optional[str] = None
    compatibility: Optional[str] = None
    data_evidence: list[Any] = field(default_factory=list)

    @property
    def local_id(self) -> str:
        return self.id.rsplit('/', 1)[-1]

    @property
    def scoped(self) -> bool:
        return self.hierarchy in ('MS', 'API')


@lru_cache(maxsize=1)
def _scoped_prefixes() -> dict[str, tuple[str, ...]]:
    """Derive every scoped host chain from ``identity.scoped_hosts``."""
    hosts = _schema().get('identity', {}).get('scoped_hosts')
    if not isinstance(hosts, dict) or not hosts:
        raise RuntimeError('ontology schema 缺少 identity.scoped_hosts')
    output: dict[str, tuple[str, ...]] = {}
    # Every hierarchy that takes part in a scoped chain, including root hosts.
    participants = {str(name) for name in hosts} | {str(value) for value in hosts.values()}
    for hierarchy in sorted(participants):
        chain: list[str] = []
        current = hierarchy
        seen = {current}
        while current in hosts:
            current = str(hosts[current])
            if current in seen:
                raise RuntimeError(f'identity.scoped_hosts 存在环: {hierarchy}')
            seen.add(current)
            chain.append(current)
        output[hierarchy] = tuple(reversed(chain)) + (hierarchy,)
    return output



@lru_cache(maxsize=1)
def _schema() -> dict:
    path = SCHEMA_PATH
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f'无法读取 ontology schema {path}: {exc}') from exc
    if not isinstance(data, dict):
        raise RuntimeError('ontology schema 根必须为对象')
    return data


def _type_records() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    hierarchy_to_type = {}
    hierarchy_to_perspective = {}
    hierarchy_to_layer = {}
    for item in _schema()['classes']['types']:
        perspective = item['perspective']
        if item.get('abstract') and item.get('levels'):
            hierarchy_to_type[item['hierarchy']] = item['type']
            hierarchy_to_perspective[item['hierarchy']] = perspective
            for level in item['levels']:
                hierarchy = f"{item['hierarchy']}-L{level['level']}"
                hierarchy_to_type[hierarchy] = item['type']
                hierarchy_to_perspective[hierarchy] = perspective
                hierarchy_to_layer[hierarchy] = level['layer']
            continue
        hierarchy = item['hierarchy']
        if not item.get('abstract'):
            hierarchy_to_type[hierarchy] = item['type']
            hierarchy_to_perspective[hierarchy] = perspective
            if item.get('layer'):
                hierarchy_to_layer[hierarchy] = item['layer']
    return hierarchy_to_type, hierarchy_to_perspective, hierarchy_to_layer


def _require_string(metadata: Mapping[str, Any], key: str) -> str:
    value = metadata.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{key} 必须为非空字符串')
    return value


def _validate_timestamp(value: str) -> None:
    if not _TIMESTAMP_RE.fullmatch(value):
        raise ValueError('timestamp 必须为带显式时区的 ISO8601 字符串')
    try:
        datetime.fromisoformat(value[:-1] + '+00:00' if value.endswith('Z') else value)
    except ValueError as exc:
        raise ValueError('timestamp 日期、时间或时区无效') from exc


def _validate_tags(value: Any) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError('tags 必须为字符串数组')
    return list(value)


def _validate_full_id(id: str, hierarchy: str) -> None:
    parts = id.split('/')
    if not parts or any(not _SEGMENT_RE.fullmatch(part) for part in parts):
        raise ValueError('id 必须为以 / 分隔的合法实体身份')
    expected = _scoped_prefixes().get(hierarchy)

    if expected is None:
        if len(parts) != 1:
            raise ValueError(f'{hierarchy} id 必须为全局身份')
        return
    if len(parts) != len(expected):
        raise ValueError(f'{hierarchy} id 必须包含宿主链 {" / ".join(expected)}')
    for part, prefix in zip(parts, expected):
        if part.split('-', 1)[0] != prefix:
            raise ValueError(f'{hierarchy} id 宿主段必须为 {prefix}')


def _validate_profile_type(
    metadata: Mapping[str, Any],
    domain_classes: Optional[Mapping[str, str]] = None,
) -> tuple[str, str]:
    hierarchy = _require_string(metadata, 'hierarchy')
    type_name = _require_string(metadata, 'type')
    hierarchy_to_type, hierarchy_to_perspective, hierarchy_to_layer = _type_records()
    if hierarchy not in hierarchy_to_type:
        raise ValueError(f'非法 hierarchy: {hierarchy}')
    if type_name in (domain_classes or {}):
        # 领域类：type 是领域类 id，hierarchy 必须等于该类声明的元本体层级
        if domain_classes[type_name] != hierarchy:
            raise ValueError('type 与 hierarchy 不一致')
    elif type_name != hierarchy_to_type[hierarchy]:
        raise ValueError('type 与 hierarchy 不一致')
    return hierarchy_to_perspective[hierarchy], hierarchy_to_layer[hierarchy]


def _validate_v2(
    metadata: Mapping[str, Any],
    allow_legacy: bool,
    domain_classes: Optional[Mapping[str, str]] = None,
) -> OntologyProfile:
    del allow_legacy  # New nested Profile v2 never permits legacy-only fields.
    forbidden = set(_schema()['profiles']['entity']['forbidden'])
    present_forbidden = sorted(forbidden & set(metadata))
    if present_forbidden:
        raise ValueError(f"Profile v2 禁止字段: {', '.join(present_forbidden)}")
    field_names = _schema()['profiles']['entity']['fields']['meta']
    properties = _schema()['properties']['meta']
    required = {name for name, spec in properties.items() if spec.get('required') is True}
    missing = sorted(required - set(metadata))
    if missing:
        raise ValueError(f"Profile v2 缺少必填字段: {', '.join(missing)}")
    unknown = sorted(set(metadata) - set(field_names))
    if unknown:
        raise ValueError(f"Profile v2 未知字段: {', '.join(unknown)}")
    perspective, hierarchy_layer = _validate_profile_type(metadata, domain_classes)
    id = _require_string(metadata, 'id')
    _validate_full_id(id, metadata['hierarchy'])
    title = _require_string(metadata, 'title')
    description = _require_string(metadata, 'description')
    timestamp = _require_string(metadata, 'timestamp')
    _validate_timestamp(timestamp)
    tags = _validate_tags(metadata['tags']) if 'tags' in metadata else []
    raw_steps = metadata.get('steps')
    if raw_steps is None:
        steps: list[dict[str, Any]] = []
    elif isinstance(raw_steps, str):
        try:
            steps = json.loads(raw_steps)
        except json.JSONDecodeError as exc:
            raise ValueError('steps 必须为 JSON 步骤数组') from exc
        if not isinstance(steps, list) or any(not isinstance(item, Mapping) for item in steps):
            raise ValueError('steps 必须为 JSON 步骤数组')
    elif isinstance(raw_steps, list) and all(isinstance(item, Mapping) for item in raw_steps):
        steps = [dict(item) for item in raw_steps]
    else:
        raise ValueError('steps 必须为 JSON 步骤数组')
    for key, spec in properties.items():
        if key not in metadata or spec.get('required') is True:
            continue
        value = metadata[key]
        if spec.get('type') == 'string' and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f'{key} 必须为非空字符串')
        if 'enum' in spec and value not in spec['enum']:
            raise ValueError(f'{key} 必须取值为 {spec["enum"]}')
    version = None
    if 'version' in metadata:
        version = metadata['version']
        if isinstance(version, bool) or not isinstance(version, int) or version not in (1,):
            raise ValueError('version 必须为整数 1')
    return OntologyProfile(
        id=id,
        type=metadata['type'],
        title=title,
        description=description,
        timestamp=timestamp,
        hierarchy=metadata['hierarchy'],
        version=version,
        tags=tags,
        perspective=perspective,
        layer_scope=hierarchy_layer,
        runtime_version=metadata.get('runtime_version'),
        configuration_source=metadata.get('configuration_source'),
        deployment=metadata.get('deployment'),
        quality_requirements=metadata.get('quality_requirements'),
        monitoring=metadata.get('monitoring'),
        alerting=metadata.get('alerting'),
        diagnosis=metadata.get('diagnosis'),
        rollback=metadata.get('rollback'),
        recovery=metadata.get('recovery'),
        migration=metadata.get('migration'),
        credential_ref=metadata.get('credential_ref'),
        evidence_status=metadata.get('evidence_status'),
        steps=steps,
        bsp_refs=list(metadata.get('bsp_refs') or []),
        main_bp=metadata.get('main_bp'),
        kind=metadata.get('kind'),
        trigger=metadata.get('trigger'),
        condition=metadata.get('condition'),
        outcome=metadata.get('outcome'),
        target=metadata.get('target'),
        dc=metadata.get('dc'),
        actor=metadata.get('actor'),
        mode=metadata.get('mode'),
        role=metadata.get('role'),
        bo_actions=list(metadata.get('bo_actions') or []),
        relations=list(metadata.get('relations') or []),
        events=list(metadata.get('events') or []),
        triggers=list(metadata.get('triggers') or []),
        behaviors=list(metadata.get('behaviors') or []),
        conditions=list(metadata.get('conditions') or []),
        candidate_pd=list(metadata.get('candidate_pd') or []),
        selected_pd=list(metadata.get('selected_pd') or []),
        actual_products=list(metadata.get('actual_products') or []),
        data_owner=metadata.get('data_owner'),
        physical_tables=list(metadata.get('physical_tables') or []),
        physical_structures=list(metadata.get('physical_structures') or []),
        external_storage=metadata.get('external_storage'),
        exemption_reason=metadata.get('exemption_reason'),
        projection_kind=metadata.get('projection_kind'),
        source_ref=metadata.get('source_ref'),
        aggregate=metadata.get('aggregate'),
        de=metadata.get('de'),
        vo=metadata.get('vo'),
        permissions=list(metadata.get('permissions') or []),
        authorization_scope=metadata.get('authorization_scope'),
        entry_type=metadata.get('entry_type'),
        side_effects=list(metadata.get('side_effects') or []),
        client_only=metadata.get('client_only'),
        sc_ref=metadata.get('sc_ref'),
        primary_sc=metadata.get('primary_sc'),
        supporting_sc=list(metadata.get('supporting_sc') or []),
        primary_ms=metadata.get('primary_ms'),
        primary_ac=metadata.get('primary_ac'),
        orchestrated_ab=list(metadata.get('orchestrated_ab') or []),
        event_contract=list(metadata.get('event_contract') or []),
        consumers=list(metadata.get('consumers') or []),
        external_dependency=list(metadata.get('external_dependency') or []),
        evidence_scope=metadata.get('evidence_scope'),
        protocol=metadata.get('protocol'),
        auth=metadata.get('auth'),
        validation=metadata.get('validation'),
        response=metadata.get('response'),
        compatibility=metadata.get('compatibility'),
        data_evidence=list(metadata.get('data_evidence') or []),
    )


def _validate_legacy(metadata: Mapping[str, Any]) -> OntologyProfile:
    legacy_fields = (
        'type', 'title', 'description', 'tags', 'timestamp', 'id',
        'perspective', 'hierarchy', 'layer_scope',
    )
    missing = [name for name in legacy_fields if name not in metadata]
    if missing:
        raise ValueError(f"旧九字段 Profile 缺少必填字段: {', '.join(missing)}")
    hierarchy = _require_string(metadata, 'hierarchy')
    type_name = _require_string(metadata, 'type')
    hierarchy_to_type, hierarchy_to_perspective, _ = _type_records()
    if hierarchy not in hierarchy_to_type and hierarchy != 'BSD':
        raise ValueError(f'非法 hierarchy: {hierarchy}')
    expected_type = 'Business Subdomain' if hierarchy == 'BSD' else hierarchy_to_type[hierarchy]
    if type_name != expected_type:
        raise ValueError('type 与 hierarchy 不一致')
    legacy_id = _require_string(metadata, 'id')
    if not _SEGMENT_RE.fullmatch(legacy_id):
        raise ValueError('id 必须为合法局部实体身份')
    perspective = _require_string(metadata, 'perspective')
    expected_perspective = 'business' if hierarchy == 'BSD' else hierarchy_to_perspective[hierarchy]
    if perspective != expected_perspective:
        raise ValueError('perspective 与 hierarchy 不一致')
    layer_scope = _require_string(metadata, 'layer_scope')
    if layer_scope not in _schema()['classes']['layers']:
        raise ValueError('layer_scope 非法')
    title = _require_string(metadata, 'title')
    description = _require_string(metadata, 'description')
    timestamp = _require_string(metadata, 'timestamp')
    _validate_timestamp(timestamp)
    tags_value = metadata.get('tags')
    if not isinstance(tags_value, list) or any(not isinstance(item, str) for item in tags_value):
        raise ValueError('旧九字段 Profile 的 tags 必须为字符串数组')
    tags = list(tags_value)
    level = metadata.get('level')
    if level is not None and (isinstance(level, bool) or not isinstance(level, int)):
        raise ValueError('level 必须为整数')
    return OntologyProfile(
        id=legacy_id,
        type=type_name,
        title=title,
        description=description,
        timestamp=timestamp,
        hierarchy=hierarchy,
        tags=tags,
        legacy=True,
        legacy_id=legacy_id,
        perspective=perspective,
        layer_scope=layer_scope,
        level=level,
    )


def parse_ontology_profile(
    frontmatter_value: Any,
    *,
    allow_legacy: bool = False,
    domain_classes: Optional[Mapping[str, str]] = None,
) -> OntologyProfile:
    """Parse a Profile v2 mapping, with flat legacy reads behind ``allow_legacy``."""
    if isinstance(frontmatter_value, str):
        match = frontmatter.FRONTMATTER_RE.match(frontmatter_value)
        frontmatter_value = frontmatter.parse(match.group(1) if match else frontmatter_value)
    if not isinstance(frontmatter_value, Mapping):
        raise ValueError('frontmatter 必须为映射')
    nested_key = _schema()['profiles']['entity']['nested_key']
    if nested_key in frontmatter_value:
        if set(frontmatter_value) != {nested_key}:
            raise ValueError(f'Profile v2 顶层只允许 {nested_key} 映射')
        nested = frontmatter_value[nested_key]
        if not isinstance(nested, Mapping):
            raise ValueError(f'{nested_key} 必须为单层映射')
        if 'full_id' in nested or 'schema_version' in nested:
            raise ValueError('旧键 full_id/schema_version 已移除；请改写为 id/version')
        return _validate_v2(nested, allow_legacy, domain_classes)
    if not allow_legacy:
        raise ValueError('缺少 ontology 嵌套 Profile v2；旧 id 仅允许兼容读取')
    return _validate_legacy(frontmatter_value)


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return '[' + ', '.join(_yaml_scalar(item) for item in value) + ']'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return str(value)


def render_ontology_profile(profile: OntologyProfile) -> str:
    """Render a complete nested Profile v2 frontmatter block."""
    lines = ['---', 'ontology:']
    values = (
        ('version', profile.version),
        ('id', profile.id),
        ('type', profile.type),
        ('title', profile.title),
        ('description', profile.description),
        ('tags', profile.tags),
        ('timestamp', profile.timestamp),
        ('hierarchy', profile.hierarchy),
        ('runtime_version', profile.runtime_version),
        ('configuration_source', profile.configuration_source),
        ('deployment', profile.deployment),
        ('quality_requirements', profile.quality_requirements),
        ('monitoring', profile.monitoring),
        ('alerting', profile.alerting),
        ('diagnosis', profile.diagnosis),
        ('rollback', profile.rollback),
        ('recovery', profile.recovery),
        ('migration', profile.migration),
        ('credential_ref', profile.credential_ref),
        ('evidence_status', profile.evidence_status),
    )
    for key, value in values:
        if value is None or (key == 'tags' and value == []):
            continue
        lines.append(f'  {key}: {_yaml_scalar(value)}')
    lines.extend(('---', ''))
    return '\n'.join(lines)

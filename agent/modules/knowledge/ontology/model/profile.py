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
    solution_facts: Optional[str] = None
    monitoring: Optional[str] = None
    alerting: Optional[str] = None
    diagnosis: Optional[str] = None
    rollback: Optional[str] = None
    recovery: Optional[str] = None
    migration: Optional[str] = None
    credential_ref: Optional[str] = None
    evidence_status: Optional[str] = None
    process_fields: dict[str, Any] = field(default_factory=dict)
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
    candidate_pl: list[Any] = field(default_factory=list)
    selected_pl: list[Any] = field(default_factory=list)
    actual_products: list[Any] = field(default_factory=list)
    data_owner: Optional[str] = None
    physical_tables: list[Any] = field(default_factory=list)
    physical_structures: list[Any] = field(default_factory=list)
    external_storage: Optional[str] = None
    exemption_reason: Optional[str] = None
    business_object_ref: Optional[str] = None
    data_domain_ref: Optional[str] = None
    projection_target: Optional[str] = None
    field_evidence: Optional[str] = None
    store_ref: Optional[str] = None
    attribute_group: Optional[str] = None
    projection_kind: Optional[str] = None
    source_ref: Optional[str] = None
    aggregate: Optional[str] = None
    de: Optional[str] = None
    vo: Optional[str] = None
    permissions: list[Any] = field(default_factory=list)
    authority: Optional[str] = None
    operation_scope: Optional[str] = None
    data_scope: Optional[str] = None
    restrictions: Optional[str] = None
    responsible_role: Optional[str] = None
    execution_actor: Optional[str] = None
    independent_rule: Optional[str] = None
    principal_dc: Optional[str] = None
    policy: Optional[str] = None
    rule_statements: Optional[str] = None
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
    stages: Optional[str] = None
    responsible_org: Optional[str] = None
    end_to_end_owner: Optional[str] = None
    value_stages: list[Any] = field(default_factory=list)
    participants: list[Any] = field(default_factory=list)
    handoff_conditions: Optional[str] = None
    inputs: list[Any] = field(default_factory=list)
    outputs: list[Any] = field(default_factory=list)
    responsibility_org: Optional[str] = None
    planning_status: Optional[str] = None
    library_id: Optional[str] = None
    service_scope: Optional[str] = None
    supported_ecs: list[Any] = field(default_factory=list)
    shared_ec: list[Any] = field(default_factory=list)
    platform_owner: Optional[str] = None
    platform_scope: Optional[str] = None
    platform_admission: Optional[str] = None
    platform_recommendation: Optional[str] = None
    platform_restrictions: Optional[str] = None
    platform_retirement: Optional[str] = None
    platform_exceptions: list[Any] = field(default_factory=list)
    platform_lifecycle: Optional[str] = None
    capability_refs: list[str] = field(default_factory=list)
    platform_service_refs: list[str] = field(default_factory=list)
    product_refs: list[str] = field(default_factory=list)
    supply_mode: Optional[str] = None
    provider: Optional[str] = None
    evidence_refs: Optional[str] = None
    exit_conditions: Optional[str] = None
    service_catalog: list[Any] = field(default_factory=list)
    service_level: Optional[str] = None
    service_constraints: Optional[str] = None
    service_access: Optional[str] = None
    implementation_systems: list[Any] = field(default_factory=list)
    consumer_systems: list[Any] = field(default_factory=list)
    library_binding: Optional[str] = None
    segment_status: Optional[str] = None
    readiness_evidence: list[Any] = field(default_factory=list)
    ec_assignments: Optional[str] = None
    primary_capability: Optional[str] = None
    applies_to_bu: list[Any] = field(default_factory=list)
    handoff_boundary: Optional[str] = None
    effective_standard: Optional[str] = None
    identity_contract: Optional[str] = None
    dimensions: Optional[str] = None
    combination_constraints: Optional[str] = None
    dimension_mapping: Optional[str] = None
    extension_points: Optional[list[str]] = None
    extension_bindings: Optional[str] = None
    model_version: Optional[str] = None
    source_version: Optional[str] = None
    source_baseline: Optional[str] = None
    evidence_scope_status: Optional[str] = None
    snapshot_id: Optional[str] = None
    review_outcome: Optional[str] = None
    exception_scope: Optional[str] = None
    planning_assumption: Optional[str] = None
    implementation_deviation: Optional[str] = None
    actual_behavior: Optional[str] = None
    main_definition_bs: Optional[str] = None
    attributes: Optional[str] = None
    identity_fields: Optional[str] = None
    states: Optional[str] = None
    transitions: Optional[str] = None
    completion_rules: Optional[str] = None
    local_extensions: Optional[str] = None
    local_extension_owner: Optional[str] = None
    overrides_public_identity: Optional[bool] = None
    independent_lifecycle: Optional[bool] = None
    external_domain_ref: Optional[str] = None
    dependency_scope: Optional[str] = None
    source_readable: Optional[bool] = None
    qualification_check_ref: Optional[str] = None
    plan_ref: Optional[str] = None
    product_classes: list[str] = field(default_factory=list)
    consumer_refs: list[Any] = field(default_factory=list)
    shared_bo: Optional[bool] = None
    reused_external_ref: Optional[str] = None
    selection_basis: Optional[str] = None
    external_platform: Optional[bool] = None
    selection_outside_platform: Optional[bool] = None
    local_extension_fields: list[Any] = field(default_factory=list)
    reused_external_ref: Optional[str] = None

    usage_scope: Optional[str] = None
    platform_selection_reason: Optional[str] = None
    candidate_owner: Optional[str] = None
    behavior_type: Optional[str] = None
    ab_bc: Optional[str] = None
    bc: Optional[str] = None
    requires_ab: Optional[str] = None
    cross_bc_target: Optional[str] = None
    cross_bc_direct_call: Optional[str] = None
    shared_ft: Optional[str] = None
    shared_fr: Optional[str] = None
    multi_client: Optional[str] = None
    simple_variant_embedded: Optional[str] = None
    service_support_requirement: Optional[str] = None
    design_decision_ref: Optional[str] = None

    @property
    def migration_notice(self) -> str:
        return f'v1 只读 {self.id} {self.type} ({self.perspective}/{self.layer_scope})'

    @property
    def local_id(self) -> str:
        return self.id.rsplit('/', 1)[-1]

    @property
    def scoped(self) -> bool:
        return self.hierarchy in _schema()['identity']['scoped_hosts']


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


def _handoff_conditions(metadata):
    def unique_fields(pairs):
        fields = {}
        for key, value in pairs:
            if key in fields:
                raise ValueError(f"交接契约重复字段 {key}")
            fields[key] = value
        return fields

    return json.loads(_require_string(metadata, 'handoff_conditions'), object_pairs_hook=unique_fields)


def _validate_attribute_groups(metadata):
    groups = json.loads(_require_string(metadata, 'attribute_group'))
    if not isinstance(groups, dict) or not groups:
        raise ValueError('attribute_group 必须是非空 JSON 对象')
    for name, group in groups.items():
        if not name.strip() or not isinstance(group, dict):
            raise ValueError('属性组必须有名称和责任声明')
        _require_string(group, 'authoritative_source')
        for key in ('writers', 'consumers'):
            values = group.get(key)
            if not isinstance(values, list) or not values or not all(
                    isinstance(item, str) and item.strip() for item in values):
                raise ValueError(f"{metadata['id']} {name} 缺少 {key}")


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


def validate_entity_id(id: str, hierarchy: str, *, legacy: bool = False) -> None:
    parts = id.split('/')
    if not parts or any(not _SEGMENT_RE.fullmatch(part) for part in parts):
        raise ValueError('id 必须为以 / 分隔的合法实体身份')
    if parts[-1].startswith('FR-') and not (legacy and hierarchy == 'FR'):
        raise ValueError('FR 仅用于阶段材料，禁止作为长期实体身份')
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
    if re.fullmatch(r'BSD-L[1-9][0-9]*', hierarchy) and hierarchy not in hierarchy_to_type:
        hierarchy = 'BSD-L3'  # 深层子域复用同一企业类型，保留原始 Profile 层级。
    if hierarchy not in hierarchy_to_layer:
        raise ValueError(f'非法 hierarchy: {hierarchy}')
    if type_name in (domain_classes or {}):
        # 领域类：type 是领域类 id，hierarchy 必须等于该类声明的元本体层级
        if domain_classes[type_name] != hierarchy:
            raise ValueError('type 与 hierarchy 不一致')
    elif type_name != hierarchy_to_type[hierarchy]:
        raise ValueError('type 与 hierarchy 不一致')
    return hierarchy_to_perspective[hierarchy], hierarchy_to_layer[hierarchy]


def _reject_aliases(hierarchy: str, identity: str) -> None:
    retired = _schema()['constraints']['migration_contract']['forbidden_target_aliases']
    for key in (hierarchy, *(part.split('-', 1)[0] for part in identity.split('/'))):
        if key in retired:
            raise ValueError(f'目标模型禁止旧别名 {key}')


def _validate_solution_facts(metadata, model):
    error = f"{metadata['id']} solution_facts 仅接受 v2 BP 已核实且无冲突的归档"
    if model != 'v2' or metadata['hierarchy'] != 'BP' or not metadata.get('main_definition_bs'):
        raise ValueError(error)
    try:
        facts = json.loads(metadata['solution_facts'])
    except (TypeError, ValueError) as exc:
        raise ValueError(error) from exc
    if not isinstance(facts, dict) or not facts:
        raise ValueError(error)
    for solution, row in facts.items():
        if (not solution.strip() or not isinstance(row, dict)
                or row.get('id') != metadata['id'] or row.get('bs') != metadata['main_definition_bs']
                or row.get('status') != 'confirmed' or row.get('approved') is not True
                or row.get('conflicts') != [] or not isinstance(row.get('evidence'), list)
                or not row['evidence'] or not all(isinstance(e, dict) and e.get('ref') and e.get('kind')
                                                  for e in row['evidence'])
                or not all(isinstance(row.get(k), str) and row[k].strip()
                           for k in ('approved_by', 'requirement', 'effective', 'source', 'revision'))):
            raise ValueError(error)
        try:
            datetime.strptime(row['effective'], '%Y-%m-%d')
        except ValueError as exc:
            raise ValueError(error) from exc


def _validate_v2(
    metadata: Mapping[str, Any],
    allow_legacy: bool,
    domain_classes: Optional[Mapping[str, str]] = None,
) -> OntologyProfile:
    contract = _schema()['constraints']['migration_contract']
    if 'dual_write' in metadata and not contract['dual_write']:
        raise ValueError('正式模型禁止双写')
    model = metadata.get('model_version')
    if model == 'v1' and not allow_legacy:
        raise ValueError('v1 只允许迁移读取')
    hierarchy = metadata.get('hierarchy')
    if model not in contract['source_versions'] and (
        'model_version' in metadata or hierarchy in contract['version_required']
    ):
        raise ValueError(f"模型版本歧义 {metadata.get('id')}，请明确 model_version")
    if model != 'v1':
        _reject_aliases(hierarchy, str(metadata.get('id', '')))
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
    if model == 'v1':
        hierarchy = _require_string(metadata, 'hierarchy')
        record = contract['legacy_types'].get(hierarchy)
        if not record:
            raise ValueError(f'v1 未登记 {hierarchy}')
        expected, perspective, hierarchy_layer = record
        allowed = {expected}
        if hierarchy == 'BS':
            allowed.update(('Business Scenario', 'Business Service'))
        if _require_string(metadata, 'type') not in allowed:
            raise ValueError(f'v1 {hierarchy} 与 type 不一致')
    else:
        perspective, hierarchy_layer = _validate_profile_type(metadata, domain_classes)
    id = _require_string(metadata, 'id')
    validate_entity_id(id, metadata['hierarchy'], legacy=model == 'v1')
    title = _require_string(metadata, 'title')
    description = _require_string(metadata, 'description')
    timestamp = _require_string(metadata, 'timestamp')
    _validate_timestamp(timestamp)
    tags = _validate_tags(metadata['tags']) if 'tags' in metadata else []
    if 'solution_facts' in metadata:
        _validate_solution_facts(metadata, model)
    if hierarchy == 'BS' and model != 'v1' and 'responsibility_org' in metadata:
        if not isinstance(metadata['responsibility_org'], str):
            raise ValueError(f'{id} BS 主责组织必须唯一')
    if 'product_classes' in metadata or 'plan_ref' in metadata:
        if hierarchy != 'PL' or model != 'v2':
            raise ValueError('产品分类引用和规划依据仅用于 v2 PL')
        refs = metadata.get('product_classes', [])
        if not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs):
            raise ValueError('product_classes 需要字符串数组')
        if 'plan_ref' in metadata:
            _require_string(metadata, 'plan_ref')
    if model == 'v2' and hierarchy in ('TC', 'PD', 'PL', 'MW', 'CMP'):
        from modules.knowledge.ontology.model import platform_supply
        platform_supply.validate(metadata, _schema()['constraints']['platform_supply'])
    if hierarchy == 'VS' and model != 'v1':
        owners = [metadata[key] for key in ('end_to_end_owner', 'responsibility_org', 'responsible_org')
                  if key in metadata]
        if len(owners) != 1 or not isinstance(owners[0], str) or not owners[0].strip():
            raise ValueError(f'{id} 端到端责任组织必须唯一')
        raw_stages = metadata.get('stages', '[]')
        if not isinstance(raw_stages, str) or not isinstance(stages := json.loads(raw_stages), list):
            raise ValueError(f'{id} stages 必须为 JSON 阶段数组')
        local_ids = set()
        for stage in stages:
            local = stage.get('id') if isinstance(stage, dict) else None
            if not isinstance(local, str) or not local.strip() or local in local_ids:
                raise ValueError(f'{id} VSS 局部标识缺失或重复 {local}')
            local_ids.add(local)
            ecs = stage.get('required_ec', [])
            if not isinstance(ecs, list) or not all(isinstance(ec, str) and ec.startswith('EC-') for ec in ecs):
                raise ValueError(f'{id} {local} required_ec 必须为 EC 标识数组')
    if model == 'v2':
        from modules.knowledge.ontology.model.system_controls import validate_control
        validate_control(hierarchy, metadata)
    if model == 'v2' and hierarchy == 'BE' and 'handoff_conditions' in metadata:
        fact = _handoff_conditions(metadata)
        if not isinstance(fact, dict) or fact.get('aggregation') != 'all':
            raise ValueError('handoff_conditions 需要 all 聚合')
        for key in ('condition', 'producer', 'impact'):
            _require_string(fact, key)
        if 'credential' in fact and _require_string(fact, 'credential').startswith('EVT-'):
            raise ValueError('系统事件需由 EVT 声明')
        topics = fact.get('topics', {})
        if not isinstance(topics, dict):
            raise ValueError('topics 需要按局部标识登记')
        for local, topic in topics.items():
            if not local.strip() or not isinstance(topic, dict):
                raise ValueError('交接主题需要标识和契约')
            for key in ('owner', 'receiver', 'credential', 'entry', 'deadline',
                        'acknowledgement', 'failure', 'transfer', 'completion'):
                _require_string(topic, key)
            mapping = topic.get('mapping')
            if not isinstance(mapping, dict) or not mapping or not all(
                    k.strip() and isinstance(v, str) and v.strip() for k, v in mapping.items()):
                raise ValueError('mapping 需要来源到目标维度的显式映射')
        objects = fact.get('objects')
        if not isinstance(objects, list) or not objects or not all(
                isinstance(ref, str) and ref.startswith('BO-') for ref in objects):
            raise ValueError('objects 需要 BO 列表')
    if model == 'v2' and hierarchy == 'SCN' and 'handoff_conditions' in metadata:
        receipt = _handoff_conditions(metadata)
        if not isinstance(receipt, dict):
            raise ValueError('交接声明需要 JSON 对象')
        if 'topic' in receipt:
            _require_string(receipt, 'topic')
            _require_string(receipt, 'confirmation')
        for key in ('event', 'receiver'):
            _require_string(receipt, key)
    if hierarchy in ('TBL', 'PDS') and 'field_evidence' in metadata:
        fields = json.loads(_require_string(metadata, 'field_evidence'))
        if not isinstance(fields, dict) or not fields or not all(
                name.strip() and isinstance(ref, str) and re.fullmatch(r'ENT-[\w-]+\.[^.]+', ref)
                for name, ref in fields.items()):
            raise ValueError('field_evidence 需要物理字段到 ENT-标识.属性组 的映射')
    if hierarchy == 'ENT' and model == 'v2' and metadata.get('business_object_ref'):
        if not _require_string(metadata, 'data_domain_ref').startswith('DD-'):
            raise ValueError('业务 ENT 的 data_domain_ref 需要唯一主要 DD')
    if hierarchy == 'ENT' and model == 'v2' and 'attribute_group' in metadata:
        _validate_attribute_groups(metadata)
    if hierarchy == 'BO' and model == 'v2':
        from modules.knowledge.ontology.model import business_objects
        business_objects.validate(metadata)
    if hierarchy == 'RR' and model != 'v1':
        for key in ('authority', 'operation_scope', 'data_scope'):
            _require_string(metadata, key)
    if hierarchy == 'BR' and model != 'v1' and metadata.get('policy') == 'amount_review':
        from modules.knowledge.ontology.model.roles_rules import review_periods
        review_periods(_require_string(metadata, 'rule_statements'))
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
        identity_contract=metadata.get('identity_contract'),
        dimensions=metadata.get('dimensions'),
        combination_constraints=metadata.get('combination_constraints'),
        dimension_mapping=metadata.get('dimension_mapping'),
        extension_points=metadata.get('extension_points'),
        extension_bindings=metadata.get('extension_bindings'),
        model_version=model,
        legacy=model == 'v1',
        tags=tags,
        perspective=perspective,
        layer_scope=hierarchy_layer,
        runtime_version=metadata.get('runtime_version'),
        configuration_source=metadata.get('configuration_source'),
        deployment=metadata.get('deployment'),
        quality_requirements=metadata.get('quality_requirements'),
        solution_facts=metadata.get('solution_facts'),
        monitoring=metadata.get('monitoring'),
        alerting=metadata.get('alerting'),
        diagnosis=metadata.get('diagnosis'),
        rollback=metadata.get('rollback'),
        recovery=metadata.get('recovery'),
        migration=metadata.get('migration'),
        credential_ref=metadata.get('credential_ref'),
        evidence_status=metadata.get('evidence_status'),
        process_fields={key: metadata[key] for key in (
            'alternatives', 'composition', 'context', 'expected_outcome', 'success_criteria',
            'operating_modes', 'input', 'output', 'object_actions', 'digital_limit')
            if key in metadata and hierarchy in ('SCN', 'BP', 'ACT')},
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
        candidate_pl=list(metadata.get('candidate_pl') or []),
        selected_pl=list(metadata.get('selected_pl') or []),
        actual_products=list(metadata.get('actual_products') or []),
        data_owner=metadata.get('data_owner'),
        physical_tables=list(metadata.get('physical_tables') or []),
        physical_structures=list(metadata.get('physical_structures') or []),
        external_storage=metadata.get('external_storage'),
        exemption_reason=metadata.get('exemption_reason'),
        business_object_ref=metadata.get('business_object_ref'),
        data_domain_ref=metadata.get('data_domain_ref'),
        projection_target=metadata.get("projection_target"),
        field_evidence=metadata.get('field_evidence'),
        store_ref=metadata.get('store_ref'),
        attribute_group=metadata.get('attribute_group'),
        projection_kind=metadata.get('projection_kind'),
        source_ref=metadata.get('source_ref'),
        aggregate=metadata.get('aggregate'),
        de=metadata.get('de'),
        vo=metadata.get('vo'),
        permissions=list(metadata.get('permissions') or []),
        authority=metadata.get('authority'),
        operation_scope=metadata.get('operation_scope'),
        data_scope=metadata.get('data_scope'),
        restrictions=metadata.get('restrictions'),
        responsible_role=metadata.get('responsible_role'),
        execution_actor=metadata.get('execution_actor'),
        independent_rule=metadata.get('independent_rule'),
        principal_dc=metadata.get('principal_dc'),
        policy=metadata.get('policy'),
        rule_statements=metadata.get('rule_statements'),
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
        stages=metadata.get('stages'),
        responsible_org=metadata.get('responsible_org'),
        end_to_end_owner=metadata.get('end_to_end_owner'),
        value_stages=list(metadata.get('value_stages') or []),
        participants=list(metadata.get('participants') or []),
        handoff_conditions=metadata.get('handoff_conditions'),
        inputs=list(metadata.get('inputs') or []),
        outputs=list(metadata.get('outputs') or []),
        responsibility_org=metadata.get('responsibility_org'),
        planning_status=metadata.get('planning_status'),
        library_id=metadata.get('library_id'),
        service_scope=metadata.get('service_scope'),
        supported_ecs=list(metadata.get('supported_ecs') or []),
        shared_ec=list(metadata.get('shared_ec') or []),
        platform_owner=metadata.get('platform_owner'),
        platform_scope=metadata.get('platform_scope'),
        platform_admission=metadata.get('platform_admission'),
        platform_recommendation=metadata.get('platform_recommendation'),
        platform_restrictions=metadata.get('platform_restrictions'),
        platform_retirement=metadata.get('platform_retirement'),
        platform_exceptions=list(metadata.get('platform_exceptions') or []),
        platform_lifecycle=metadata.get('platform_lifecycle'),
        capability_refs=metadata.get('capability_refs', []),
        platform_service_refs=metadata.get('platform_service_refs', []),
        product_refs=metadata.get('product_refs', []),
        supply_mode=metadata.get('supply_mode'),
        provider=metadata.get('provider'),
        evidence_refs=metadata.get('evidence_refs'),
        exit_conditions=metadata.get('exit_conditions'),
        service_catalog=list(metadata.get('service_catalog') or []),
        service_level=metadata.get('service_level'),
        service_constraints=metadata.get('service_constraints'),
        service_access=metadata.get('service_access'),
        implementation_systems=list(metadata.get('implementation_systems') or []),
        consumer_systems=list(metadata.get('consumer_systems') or []),
        library_binding=metadata.get('library_binding'),
        segment_status=metadata.get('segment_status'),
        readiness_evidence=list(metadata.get('readiness_evidence') or []),
        ec_assignments=metadata.get('ec_assignments'),
        primary_capability=metadata.get('primary_capability'),
        applies_to_bu=list(metadata.get('applies_to_bu') or []),
        handoff_boundary=metadata.get('handoff_boundary'),
        effective_standard=metadata.get('effective_standard'),
        source_version=metadata.get('source_version'),
        source_baseline=metadata.get('source_baseline'),
        evidence_scope_status=metadata.get('evidence_scope_status'),
        snapshot_id=metadata.get('snapshot_id'),
        review_outcome=metadata.get('review_outcome'),
        exception_scope=metadata.get('exception_scope'),
        planning_assumption=metadata.get('planning_assumption'),
        implementation_deviation=metadata.get('implementation_deviation'),
        actual_behavior=metadata.get('actual_behavior'),
        main_definition_bs=metadata.get('main_definition_bs'),
        attributes=metadata.get('attributes'),
        identity_fields=metadata.get('identity_fields'),
        states=metadata.get('states'),
        transitions=metadata.get('transitions'),
        completion_rules=metadata.get('completion_rules'),
        local_extensions=metadata.get('local_extensions'),
        local_extension_owner=metadata.get('local_extension_owner'),
        overrides_public_identity=metadata.get('overrides_public_identity'),
        independent_lifecycle=metadata.get('independent_lifecycle'),
        external_domain_ref=metadata.get('external_domain_ref'),
        dependency_scope=metadata.get('dependency_scope'),
        source_readable=metadata.get('source_readable'),
        qualification_check_ref=metadata.get('qualification_check_ref'),
        plan_ref=metadata.get('plan_ref'),
        product_classes=metadata.get('product_classes', []),
        consumer_refs=list(metadata.get('consumer_refs') or []),
        shared_bo=metadata.get('shared_bo'),
        reused_external_ref=metadata.get('reused_external_ref'),
        local_extension_fields=list(metadata.get('local_extension_fields') or []),
        selection_basis=metadata.get('selection_basis'),
        external_platform=metadata.get('external_platform'),
        selection_outside_platform=metadata.get('selection_outside_platform'),
        usage_scope=metadata.get('usage_scope'),
        platform_selection_reason=metadata.get('platform_selection_reason'),
        candidate_owner=metadata.get('candidate_owner'),
        behavior_type=metadata.get('behavior_type'),
        ab_bc=metadata.get('ab_bc'),
        bc=metadata.get('bc'),
        requires_ab=metadata.get('requires_ab'),
        cross_bc_target=metadata.get('cross_bc_target'),
        cross_bc_direct_call=metadata.get('cross_bc_direct_call'),
        shared_ft=metadata.get('shared_ft'),
        shared_fr=metadata.get('shared_fr'),
        multi_client=metadata.get('multi_client'),
        simple_variant_embedded=metadata.get('simple_variant_embedded'),
        service_support_requirement=metadata.get('service_support_requirement'),
        design_decision_ref=metadata.get('design_decision_ref'),
    )


def check_runtime_metadata(metadata: Mapping[str, Any]) -> None:
    """拒绝将主定义交给旧版的平铺字段或文件名回退逻辑。"""
    if ("local_id" in metadata or "definitions" in metadata or
            ("model_version" in metadata and
             metadata["model_version"] not in _schema()["constraints"]["migration_contract"]["source_versions"])):
        raise ValueError("模型版本不兼容，不能按旧格式解释主定义")


def require_writable_model(version, *, schema=False):
    model = _schema()
    target = model["version"] if schema else model["constraints"]["migration_contract"]["target_version"]
    if version != target:
        raise ValueError("模型版本不兼容，禁止写入")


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
    if hierarchy in {'BO-L1', 'BO-L2', 'TC-L1', 'TC-L2', 'TC-L3', 'TC-L4', 'TS', 'MDG', 'CAP', 'BL', 'PL', 'SLN'}:
        raise ValueError(f'旧模型 hierarchy 不再允许: {hierarchy}')
    if hierarchy not in hierarchy_to_type and hierarchy != 'BSD':
        raise ValueError(f'非法 hierarchy: {hierarchy}')
    expected_type = hierarchy_to_type[hierarchy]
    legacy_bs_types = {'Business Segment', 'Business Service', 'Business Scenario'}
    if hierarchy == 'BS' and type_name in legacy_bs_types:
        # Old flat v1 input remains readable; it is never written as a target
        # v2 identity (v2 rejects these names through expected_type).
        pass
    elif type_name == 'Tech Stack' or hierarchy == 'TS':
        raise ValueError('独立 TS 已取消；请迁入技术服务型 PL 的内嵌服务目录')
    elif type_name != expected_type:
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
    check_runtime_metadata(frontmatter_value)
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
    contract = _schema()['constraints']['migration_contract']
    if profile.model_version is not None and not profile.legacy:
        require_writable_model(profile.model_version)
    if profile.legacy:
        raise ValueError('旧模型只读，禁止写入目标模型')
    _reject_aliases(profile.hierarchy, profile.id)
    if profile.hierarchy in contract['version_required']:
        _validate_profile_type(vars(profile))
    lines = ['---', 'ontology:']
    values = (
        ('version', profile.version),
        ('model_version', contract['target_version']),
        ('id', profile.id),
        ('type', profile.type),
        ('title', profile.title),
        ('description', profile.description),
        ('tags', profile.tags),
        ('timestamp', profile.timestamp),
        ('hierarchy', profile.hierarchy),
        ('identity_contract', profile.identity_contract),
        ('dimensions', profile.dimensions),
        ('combination_constraints', profile.combination_constraints),
        ('dimension_mapping', profile.dimension_mapping),
        ('extension_points', profile.extension_points),
        ('extension_bindings', profile.extension_bindings),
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
    if profile.hierarchy in ('BE', 'SCN'):
        values += (('handoff_conditions', profile.handoff_conditions),)
    from modules.knowledge.ontology.model.system_controls import FIELDS
    if profile.hierarchy in FIELDS:
        name = FIELDS[profile.hierarchy]
        values += ((name, getattr(profile, name)),)
    if profile.hierarchy == 'EVT':
        values += (('source_ref', profile.source_ref),)
    if profile.hierarchy == 'BP':
        values += (('main_definition_bs', profile.main_definition_bs),
                   ('solution_facts', profile.solution_facts))
    if profile.hierarchy in ('SCN', 'BP', 'ACT'):
        values += tuple(profile.process_fields.items())
        values += (('trigger', profile.trigger), ('target', profile.target),
                   ('outcome', profile.outcome), ('main_bp', profile.main_bp))
        if profile.steps:
            values += (('steps', json.dumps(profile.steps, ensure_ascii=False)),)
    if profile.hierarchy == 'UC':
        values += tuple((key, getattr(profile, key)) for key in (
            'trigger', 'role', 'usage_scope', 'condition', 'sc_ref', 'client_only'))
    if profile.hierarchy == 'TC':
        from modules.knowledge.ontology.model.platform_supply import POLICY_FIELDS
        values += tuple((key, getattr(profile, key)) for key in POLICY_FIELDS if getattr(profile, key))
    if profile.hierarchy == 'PL':
        from modules.knowledge.ontology.model.platform_supply import SERVICE_FIELDS
        values += tuple((key, getattr(profile, key)) for key in (
            'supply_mode', 'provider', 'evidence_refs', 'capability_refs',
            'product_classes', 'planning_status', 'plan_ref', 'consumer_refs', *SERVICE_FIELDS)
            if getattr(profile, key) != [])
    if profile.hierarchy in ('MW', 'CMP'):
        values += tuple((key, getattr(profile, key)) for key in (
            'platform_service_refs', 'product_refs', 'capability_refs')
                        if getattr(profile, key))
    if profile.hierarchy in ('AGG', 'DE', 'VO', 'ENT'):
        values += (('business_object_ref', profile.business_object_ref),)
    if profile.hierarchy == 'ENT':
        values += tuple((key, getattr(profile, key)) for key in (
            'data_domain_ref', 'store_ref', 'attribute_group', 'projection_kind'))
    if profile.hierarchy in ('TBL', 'PDS'):
        values += tuple((key, getattr(profile, key)) for key in (
            'projection_target', 'projection_kind', 'field_evidence', 'exemption_reason'))
    if profile.hierarchy in ('API', 'AC', 'MS', 'AS') and profile.data_evidence:
        values += (('data_evidence', profile.data_evidence),)
    if profile.hierarchy == 'BO':
        values += tuple((key, getattr(profile, key)) for key in (
            'main_definition_bs', 'shared_bo', 'identity_fields', 'attributes',
            'states', 'transitions', 'completion_rules', 'independent_lifecycle',
            'local_extensions', 'local_extension_owner', 'overrides_public_identity',
            'reused_external_ref'))
        if profile.local_extension_fields:
            values += (('local_extension_fields', profile.local_extension_fields),)
    if profile.hierarchy in ('RR', 'BR', 'ACT'):
        values += tuple((key, getattr(profile, key)) for key in (
            'authority', 'operation_scope', 'data_scope', 'restrictions',
            'responsible_role', 'execution_actor', 'independent_rule', 'principal_dc',
            'policy', 'rule_statements'))
    if profile.hierarchy == 'BS':
        values += tuple((key, getattr(profile, key)) for key in (
            'service_scope', 'effective_standard', 'ec_assignments', 'library_binding',
            'library_id', 'segment_status', 'planning_status', 'applies_to_bu',
            'primary_capability', 'handoff_boundary', 'readiness_evidence'))
    if profile.hierarchy in ('VC', 'VS', 'BS'):
        values += (('responsibility_org', profile.responsibility_org),
                   ('responsible_org', profile.responsible_org))
    if profile.hierarchy == 'VS':
        values += (('end_to_end_owner', profile.end_to_end_owner),
                   ('trigger', profile.trigger), ('target', profile.target),
                   ('outcome', profile.outcome), ('stages', profile.stages))
    for key, value in values:
        if value is None or (key == 'tags' and value == []):
            continue
        lines.append(f'  {key}: {_yaml_scalar(value)}')
    lines.extend(('---', ''))
    return '\n'.join(lines)

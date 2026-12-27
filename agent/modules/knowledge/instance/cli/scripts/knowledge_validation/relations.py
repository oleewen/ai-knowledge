"""Deterministic relationship rules derived from the ontology schema SSOT."""
import re

from .rules_loader import (
    load_inverse, load_allowed, load_required, load_one_to_one, load_cross_layer_backwrite,
    load_cross_layer_oneside, load_scope_to_bsd_kind, load_bsd_levels,
)

# 规则表惰性加载：bootstrap/federation-write 路径仅需 kind()，不应加载无关规则。
INVERSE = ALLOWED = REQUIRED = ONE_TO_ONE = CROSS_LAYER_BACKWRITE = CROSS_LAYER_ONESIDE = None
LAYER_CROSS = 'LAYER_CROSS'
# BSD 层级映射由 schema.json 派生；保留惰性加载以兼容 bootstrap 路径。
SCOPE_TO_BSD_KIND = None
BSD_SUFFIX_TO_KIND = None
BSD_DEFAULT_KIND = None
_EDGE_RULES = None
ID = re.compile(r'(?<![\w-])(?:[A-Z]+-[A-Za-z0-9_][A-Za-z0-9_-]*)(?:/[A-Z]+-[A-Za-z0-9_][A-Za-z0-9_-]*)*(?![\w-])')


def reset_bsd_rules():
    global SCOPE_TO_BSD_KIND, BSD_SUFFIX_TO_KIND, BSD_DEFAULT_KIND
    SCOPE_TO_BSD_KIND = BSD_SUFFIX_TO_KIND = BSD_DEFAULT_KIND = None


def _ensure_bsd_rules():
    global SCOPE_TO_BSD_KIND, BSD_SUFFIX_TO_KIND, BSD_DEFAULT_KIND
    if SCOPE_TO_BSD_KIND is not None:
        return
    mapping = load_scope_to_bsd_kind()
    if not mapping:
        raise RuntimeError('schema.json 未声明 BSD 层级映射')
    SCOPE_TO_BSD_KIND = dict(mapping)
    BSD_SUFFIX_TO_KIND = {
        f"-L{item['level']}": f"BSD{item['level']}"
        for item in load_bsd_levels()
    }
    BSD_DEFAULT_KIND = sorted(set(mapping.values()))[0]


def _ensure_rules():
    global INVERSE, ALLOWED, REQUIRED, ONE_TO_ONE, CROSS_LAYER_BACKWRITE, CROSS_LAYER_ONESIDE
    _ensure_bsd_rules()
    if INVERSE is None:
        INVERSE = load_inverse()
        ALLOWED = load_allowed()
        REQUIRED = load_required()
        ONE_TO_ONE = load_one_to_one()
        CROSS_LAYER_BACKWRITE = load_cross_layer_backwrite()
        CROSS_LAYER_ONESIDE = load_cross_layer_oneside()


def kind(eid, scope_by_id=None):
    """实体类型。BSD 层级按显式层级、ID 后缀、定义层和默认层级依次判定。

    领域类归属由 ``check()`` 内部的 domain_types 映射单独参与允许边匹配，
    本函数始终返回元层级，以免领域实体失去通用关系语义（如 ENT 的 implements_to）。
    """
    value = eid.rsplit('/',1)[-1]
    prefix = value.split('-',1)[0]
    if prefix == 'BSD':
        _ensure_bsd_rules()
        if scope_by_id and re.fullmatch(r"-L[1-9][0-9]*", scope_by_id.get(value, "")):
            return "BSD" + scope_by_id[value][2:]
        for suffix, kind_name in BSD_SUFFIX_TO_KIND.items():
            if value.endswith(suffix):
                return kind_name
        if scope_by_id and value in scope_by_id:
            scope = scope_by_id[value]
            return BSD_SUFFIX_TO_KIND.get(scope, SCOPE_TO_BSD_KIND.get(scope, BSD_DEFAULT_KIND))
        return BSD_DEFAULT_KIND
    return prefix


def parse(body, prose):
    section = None
    verb = None
    edges = []
    declarations = set()
    for line in prose(body, keep_inline_code=True).splitlines():
        heading = re.match(r'^##\s+(.+?)\s*$', line)
        if heading:
            section = heading[1]; verb = None
        field = re.match(r'^\s*(?:[-*]\s+)?`?([a-z_]+)`?\s*:\s*(.*)$', line)
        if field:
            verb, value = field.groups()
            if section in ('关系','跨视角'):
                declarations.add(verb)
        elif verb and re.match(r'^\s+[-*]\s+',line):
            value = line
        else:
            if line.strip():
                verb = None
            continue
        if section not in ('关系','跨视角'):
            continue
        # IDs in link labels count, destinations do not create extra targets.
        value = re.sub(r'\[([^\]]*)\]\([^)]*\)',r'\1',value)
        for target in dict.fromkeys(ID.findall(value)):
            edges.append((verb,target,section))
    return edges, declarations


def _edge_rules():
    """共用契约按需加载：bootstrap/迁移路径只取 kind()，导入期不得拉起 agent 模块树。"""
    global _EDGE_RULES
    if _EDGE_RULES is None:
        from ._domain import ensure_agent_root

        ensure_agent_root()
        from modules.knowledge.ontology.model import edge_rules

        _EDGE_RULES = edge_rules
    return _EDGE_RULES


def _allowed_edge(allowed, verb, src_kind, dst_kind, src_domain, dst_domain) -> bool:
    """元层级与领域类 id 都参与允许边匹配（任一组合命中即允许）。"""
    rules = _edge_rules()
    return rules.edge_allowed(
        allowed.get(verb, set()),
        rules.entity_kinds(src_kind, src_domain),
        rules.entity_kinds(dst_kind, dst_domain),
    )




def _technology_runtime_check(report, entity, edges):
    """Report technical runtime evidence and credential safety at the public seam."""
    meta = entity.get("meta") or {}
    if str(meta.get("perspective") or "") != "technical":
        return
    from .context import AGENT
    import json
    schema = json.loads((AGENT / "modules/knowledge/ontology/model/schemas/schema.json").read_text(encoding="utf-8"))
    rules = _edge_rules()
    for status, rule, evidence in rules.technology_findings(meta, str(entity.get("body") or ""), schema):
        report.add("relations", status, entity["path"], rule, evidence)


def check(report, entities, resolve_target, perspective, *, domain_classes=None, domain_relations=None):
    _ensure_rules()
    domain_classes = dict(domain_classes or {})
    allowed = {verb: set(edges) for verb, edges in ALLOWED.items()}
    inverse = dict(INVERSE)
    domain_types = {}
    for e in entities:
        meta = e.get('meta') or {}
        type_id = str(meta.get('type') or '')
        if type_id in domain_classes:
            entity_id = e.get('id', e['id'])
            domain_types[entity_id] = type_id
            domain_types[entity_id.rsplit('/', 1)[-1]] = type_id
    domain_specs = []
    for name, spec in dict(domain_relations or {}).items():
        if not isinstance(spec, dict):
            continue
        item = dict(spec)
        item['verb'] = str(spec.get('verb') or name)
        domain_specs.append(item)
    _edge_rules().apply_domain_relations(allowed, inverse, domain_specs)
    index = {}
    scope_by_id = {}
    for e in entities:
        index.setdefault(e.get('id',e['id']),[]).append(e)
        meta = e.get('meta') or {}
        scope = meta.get('layer_scope')
        hierarchy = str(meta.get('hierarchy') or '')
        if hierarchy.startswith('BSD-L'):
            scope = hierarchy[3:]
        elif hierarchy == 'BSD' and meta.get('level'):
            scope = f"-L{meta['level']}"
        if scope:
            scope_by_id[e['id']] = scope
    incoming = {}
    for e in entities:
        if not e['selected']:
            continue
        add = lambda status,rule,msg: report.add('relations',status,e['path'],rule,msg)
        if not e['valid']:
            add('NOT_RUN','relations.dependencies','结构/身份字段错误，关系结论未执行')
            continue
        src = kind(e['id'], scope_by_id)
        edges = e['edges']
        _technology_runtime_check(report, e, edges)
        from .rules_loader import _schema as _load_schema
        related = {row.get('id'): row for row in entities if row.get('id')}
        related.update({k.rsplit('/',1)[-1]: v for k,v in list(related.items())})
        for status, rule, evidence in _edge_rules().business_capability_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for status, rule, evidence in _edge_rules().domain_model_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for status, rule, evidence in _edge_rules().process_model_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for status, rule, evidence in _edge_rules().product_coverage_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for status, rule, evidence in _edge_rules().data_lineage_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for status, rule, evidence in _edge_rules().product_behavior_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for status, rule, evidence in _edge_rules().entrypoint_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for status, rule, evidence in _edge_rules().service_capability_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for status, rule, evidence in _edge_rules().shared_object_findings({**e, 'edges': edges}, _load_schema(), related):
            add(status, rule, evidence)
        for required in REQUIRED.get(src,[]):
            values = [t for v,t,s in edges if v==required]
            add('PASS' if values else 'FAIL','relations.required',f'{required}: {len(values)} 个目标')
        for verb in e['declarations']:
            if verb not in allowed:
                add('FAIL','relations.verb',f'未知或退役关系字段 {verb}')
        if src in ('MS','AS','API') and e.get('identity_status')!='PASS':
            add('UNVERIFIED','relations.scoped_identity','完整宿主身份未核实')
            continue
        for verb,target,section in edges:
            dst = kind(target, scope_by_id)
            if (src,verb,dst) in CROSS_LAYER_BACKWRITE:
                add('FAIL','relations.cross_layer_backwrite',f'不允许跨层回写 {src}.{verb} → {dst}')
                continue
            if (verb == 'children' and (src == 'BD' or src.startswith('BSD')) and dst.startswith('BSD')
                    and any(row['layer'] != e['layer'] for row in index.get(target, ()))):
                add('FAIL', 'relations.allowed', f'不允许 {src}.children → {dst} 跨层回写')
                continue
            if not _allowed_edge(allowed, verb, src, dst,
                                domain_types.get(e.get('id', e['id'])),
                                domain_types.get(target) or domain_types.get(target.rsplit('/',1)[-1])):
                # BSD 层级依赖 layer_scope；目标不在已读范围时无法判层，不作 FAIL。
                _leaf = target.rsplit('/',1)[-1]
                if _leaf.startswith('BSD-') and _leaf not in scope_by_id:
                    add('UNVERIFIED','relations.allowed',f'{verb} → {target}：目标 BSD 层级未核实（跨库）')
                    continue
                add('FAIL','relations.allowed',f'不允许 {src}.{verb} → {dst}')
                continue
            add('PASS','relations.allowed',f'{verb} → {target}')
            wanted = '跨视角' if verb in ('uses_to','used_by') else '关系'
            optional_map = verb in ('maps_to','mapped_by') and verb not in REQUIRED.get(src,[]) and perspective(src)!=perspective(dst)
            if section != wanted and not (optional_map and section=='跨视角'):
                add('FAIL','relations.position',f'{verb} → {target} 应位于 {wanted}')
            if (src,verb,dst) in (('PD','uses_to','SYS'),('SYS','used_by','PD')):
                if src=='SYS':
                    add('UNVERIFIED','relations.consumption_legacy','已有 SYS.used_by 不作消费事实源；视图仅从已读 PD 声明派生')
                else:
                    add(LAYER_CROSS,'relations.reverse','跨层单向关系；反向视图由目标侧或已读范围派生')
                continue
            target_entity, status, evidence = resolve_target(target, index, e)
            add(status,'relations.target',f'{target}: {evidence}')
            if status != 'PASS':
                add('NOT_RUN' if status=='FAIL' else 'UNVERIFIED','relations.reverse',f'{target}: 依赖目标核验')
                continue
            if ((src, verb, dst) == ('SC', 'uses_to', 'SC')
                    and e.get('root') != target_entity.get('root')):
                add('PASS','relations.reverse','跨库 SC 由消费方声明，反向派生')
            elif (src, verb, dst) == ('BO', 'maps_to', 'BO'):
                add('PASS', 'relations.reverse', '关联对象由消费方声明')
            elif (src,verb,dst) in CROSS_LAYER_ONESIDE or (
                    getattr(e.get('profile'), 'model_version', None) == 'v2'
                    and (src, verb, dst) == ('SR', 'implements_to', 'BR')):
                add(LAYER_CROSS,'relations.reverse','跨层单向关系；由下层单侧维护，上层不回写')
            else:
                reverse = any(v==inverse.get(verb) and t==e.get('id',e['id']) for v,t,s in target_entity['edges'])
                add('PASS' if reverse else 'FAIL','relations.reverse',f'{target}.{inverse.get(verb)} → {e["id"]}')
        # Execution and storage mappings can have multiple targets.
        scalar = ("parent",) if src in {"AC", "AS", "API", "SC", "ENT", "TBL", "PDS", "MW", "CMP"} else ("parent", "implements_to")
        if src in {"MW", "CMP"}:
            apps = {t for v, t, _ in edges if v == "implements_to" and t.startswith("APP-")}
            if len(apps) > 1:
                add("FAIL", "relations.cardinality", "运行绑定只能归属一个 APP")
        for verb in scalar:
            targets = set(t for v,t,s in edges if v==verb)
            add('FAIL' if len(targets)>1 else 'PASS','relations.cardinality',f'{verb} 宿主数量 {len(targets)}，上限 1')
        for sk,verb,tk in ONE_TO_ONE:
            if src != sk:
                continue
            targets = set(t for v,t,s in edges if v==verb and kind(t, scope_by_id)==tk)
            add('FAIL' if len(targets)>1 else 'PASS','relations.cardinality',f'{verb} → {tk} 数量 {len(targets)}，上限 1')
    # Ticket #17: a business library cannot bind multiple Business Segment entities.
    try:
        import json
        from .context import AGENT
        schema_doc = json.loads((AGENT / "modules/knowledge/ontology/model/schemas/schema.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        schema_doc = {}
    segment_cfg = (schema_doc.get("constraints") or {}).get("segment_onboarding", {}) if isinstance(schema_doc, dict) else {}
    if segment_cfg.get("one_bs_per_library"):
        library_bindings = {}
        for row in entities:
            meta = row.get("meta") or {}
            if kind(row.get("id", row.get("id", "")), scope_by_id) != "BS":
                continue
            library = str(meta.get("library_binding") or meta.get("library_id") or "").strip()
            if library:
                library_bindings.setdefault(library, []).append(row.get("id", row.get("id", "")))
        for library, segments in library_bindings.items():
            if len(segments) > 1:
                report.add("relations", "FAIL", report.context["bundle"], "relations.segment_onboarding",
                           f"业务库 {library} 被多个 BS 绑定: {sorted(segments)}")
    # Inspect all read entities for the reverse side of a 1:1 edge, even in a selected batch.
    for e in entities:
        if not e['valid']:
            continue
        for verb,target,section in e['edges']:
            key=(kind(e['id'], scope_by_id),verb,kind(target, scope_by_id))
            if key in ONE_TO_ONE:
                incoming.setdefault((key,target),set()).add(e.get('id',e['id']))
    for (key,target), sources in incoming.items():
        if len(sources)>1:
            report.add('relations','FAIL',target,'relations.cardinality',f'{key}: 多个入边 {sorted(sources)}')
    report.add('relations','UNVERIFIED',report.context['bundle'],'relations.federation_coverage','未覆盖整个联邦的入边与反向完整性；本地检查不能证明全局结论')

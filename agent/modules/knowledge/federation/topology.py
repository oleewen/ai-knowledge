"""结构分类与联邦只读遍历。不导入 core，也不导入 federation。"""
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
import re

from modules.knowledge.instance.document import markdown as document
from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.profile import parse_ontology_profile
from modules.knowledge.instance.identity import Catalog, kind
from modules.knowledge.federation import links, relations
from modules.knowledge.federation._context import Snapshot, contained, git_info, resolve
from modules.knowledge.federation._markdown import prose_only
from modules.knowledge.federation.manifest import link_scalar, parse_entries
from modules.knowledge.federation.relations import ID


class Report:
    def __init__(self):
        self.context = {}
        self.checks = []
        self.snapshot = Snapshot()

    def add(self, domain, status, obj, rule, evidence, limits=None):
        self.checks.append({'domain':domain,'status':status,'object':str(obj),'rule':rule,
                            'evidence':evidence,'limits':limits or []})

    def finish(self):
        changes = self.snapshot.changed()
        if changes:
            for item in self.checks:
                if item['status']=='PASS':
                    item['status']='UNVERIFIED'
                    item['limits'].append('读取期间快照变化；需重新核验')
            for key in ('identities','consumption','coverage'):
                for row in self.context.get(key,[]):
                    if row.get('status')=='PASS':
                        row['status']='UNVERIFIED'
                        row['evidence']='读取期间来源变化，需重新核验'
            if 'migration' in self.context:
                self.context['migration']['blockers'].append('读取期间来源变化，需重新预览')
            self.add('context','UNVERIFIED',changes,'snapshot.changed','读取期间来源变化')
        counts = Counter(x['status'] for x in self.checks)
        status = 'FAIL' if counts['FAIL'] else 'INCOMPLETE' if counts['UNVERIFIED'] or counts['NOT_RUN'] else 'PASS'
        self.context['source_hashes'] = dict(self.snapshot.files)
        return {'version':1,'status':status,'context':self.context,'checks':self.checks,
                'summary':{s:counts[s] for s in ('PASS','FAIL','UNVERIFIED','NOT_APPLICABLE','LAYER_CROSS','NOT_RUN')}}


def entity_candidate(path, root, meta):
    rel = path.relative_to(root)
    if len(rel.parts)<2 or rel.parts[0]!='knowledge':
        return False
    if path.name in document.RESERVED_NAMES | {'README.md','extraction_report.md','perspective-meta.md'} or path.name.endswith('-entities.md'):
        return False
    if any(p in ('chapters','overview') for p in rel.parts[1:-1]):
        return False
    ontology = meta.get('ontology')
    return bool(
        meta.get('id') or meta.get('id') or meta.get('hierarchy')
        or (isinstance(ontology, dict) and (ontology.get('id') or ontology.get('hierarchy')))
        or meta.get('type') in document.HIERARCHY_TO_TYPE.values()
        or re.match(r'^[A-Z]+-',path.stem)
    )


def _profile_meta(profile, layer):
    return {
        'ontology': {
            'version': profile.version,
            'id': profile.id,
            'type': profile.type,
            'title': profile.title,
            'description': profile.description,
            'tags': list(profile.tags),
            'timestamp': profile.timestamp,
            'hierarchy': profile.hierarchy,
        },
        'version': profile.version,
        'id': profile.id,
        'type': profile.type,
        'title': profile.title,
        'description': profile.description,
        'tags': list(profile.tags),
        'timestamp': profile.timestamp,
        'hierarchy': profile.hierarchy,
        'id': profile.local_id,
        'perspective': profile.perspective,
        'layer_scope': layer,
        'level': profile.level,
        'runtime_version': profile.runtime_version,
        'configuration_source': profile.configuration_source,
        'deployment': profile.deployment,
        'quality_requirements': profile.quality_requirements,
        'monitoring': profile.monitoring,
        'alerting': profile.alerting,
        'diagnosis': profile.diagnosis,
        'rollback': profile.rollback,
        'recovery': profile.recovery,
        'migration': profile.migration,
        'credential_ref': profile.credential_ref,
        'evidence_status': profile.evidence_status,
        'steps': list(profile.steps),
        'bsp_refs': list(profile.bsp_refs),
        'main_bp': profile.main_bp,
        'kind': profile.kind,
        'trigger': profile.trigger,
        'condition': profile.condition,
        'outcome': profile.outcome,
        'target': profile.target,
        'dc': profile.dc,
        'actor': profile.actor,
        'mode': profile.mode,
        'role': profile.role,
        'bo_actions': list(profile.bo_actions),
        'relations': list(profile.relations),
        'events': list(profile.events),
        'triggers': list(profile.triggers),
        'behaviors': list(profile.behaviors),
        'conditions': list(profile.conditions),
        'candidate_pl': list(profile.candidate_pl),
        'selected_pl': list(profile.selected_pl),
        'actual_products': list(profile.actual_products),
        'data_owner': profile.data_owner,
        'physical_tables': list(profile.physical_tables),
        'physical_structures': list(profile.physical_structures),
        'external_storage': profile.external_storage,
        'exemption_reason': profile.exemption_reason,
        'projection_kind': profile.projection_kind,
        'source_ref': profile.source_ref,
        'aggregate': profile.aggregate,
        'de': profile.de,
        'vo': profile.vo,
        'permissions': list(profile.permissions),
        'authorization_scope': profile.authorization_scope,
        'rule_statements': profile.rule_statements,
        'entry_type': profile.entry_type,
        'side_effects': list(profile.side_effects),
        'client_only': profile.client_only,
        'sc_ref': profile.sc_ref,
        'primary_sc': profile.primary_sc,
        'supporting_sc': list(profile.supporting_sc),
        'primary_ms': profile.primary_ms,
        'primary_ac': profile.primary_ac,
        'orchestrated_ab': list(profile.orchestrated_ab),
        'event_contract': list(profile.event_contract),
        'consumers': list(profile.consumers),
        'external_dependency': list(profile.external_dependency),
        'evidence_scope': profile.evidence_scope,
        'protocol': profile.protocol,
        'auth': profile.auth,
        'validation': profile.validation,
        'response': profile.response,
        'compatibility': profile.compatibility,
        'data_evidence': list(profile.data_evidence),
        'value_stages': list(profile.value_stages),
        'participants': list(profile.participants),
        'handoff_conditions': profile.handoff_conditions,
        'inputs': list(profile.inputs),
        'outputs': list(profile.outputs),
        'responsibility_org': profile.responsibility_org,
        'planning_status': profile.planning_status,
        'library_id': profile.library_id,
        'service_scope': profile.service_scope,
        'supported_ecs': list(profile.supported_ecs),
        'shared_ec': list(profile.shared_ec),
        'platform_owner': profile.platform_owner,
        'platform_scope': profile.platform_scope,
        'platform_admission': profile.platform_admission,
        'platform_recommendation': profile.platform_recommendation,
        'platform_restrictions': profile.platform_restrictions,
        'platform_retirement': profile.platform_retirement,
        'platform_exceptions': list(profile.platform_exceptions),
        'platform_lifecycle': profile.platform_lifecycle,
        'service_catalog': list(profile.service_catalog),
        'service_level': profile.service_level,
        'service_constraints': profile.service_constraints,
        'service_access': profile.service_access,
        'implementation_systems': list(profile.implementation_systems),
        'consumer_systems': list(profile.consumer_systems),
        'library_binding': profile.library_binding,
        'segment_status': profile.segment_status,
        'readiness_evidence': list(profile.readiness_evidence),
        'ec_assignments': profile.ec_assignments,
        'stages': profile.stages,
        'responsible_org': profile.responsible_org,
        'primary_capability': profile.primary_capability,
        'applies_to_bu': list(profile.applies_to_bu),
        'handoff_boundary': profile.handoff_boundary,
        'effective_standard': profile.effective_standard,
        'source_version': profile.source_version,
        'source_baseline': profile.source_baseline,
        'evidence_scope_status': profile.evidence_scope_status,
        'snapshot_id': profile.snapshot_id,
        'review_outcome': profile.review_outcome,
        'exception_scope': profile.exception_scope,
        'planning_assumption': profile.planning_assumption,
        'implementation_deviation': profile.implementation_deviation,
        'actual_behavior': profile.actual_behavior,
        'main_definition_bs': profile.main_definition_bs,
        'local_extension_owner': profile.local_extension_owner,
        'overrides_public_identity': profile.overrides_public_identity,
        'independent_lifecycle': profile.independent_lifecycle,
        'external_domain_ref': profile.external_domain_ref,
        'dependency_scope': profile.dependency_scope,
        'source_readable': profile.source_readable,
        'qualification_check_ref': profile.qualification_check_ref,
        'consumer_refs': list(profile.consumer_refs),
        'shared_bo': profile.shared_bo,
        'reused_external_ref': profile.reused_external_ref,
        'selection_basis': profile.selection_basis,
        'external_platform': profile.external_platform,
        'selection_outside_platform': profile.selection_outside_platform,
        'local_extension_fields': list(profile.local_extension_fields),
        'usage_scope': profile.usage_scope,
        'platform_selection_reason': profile.platform_selection_reason,
        'candidate_owner': profile.candidate_owner,
        'behavior_type': profile.behavior_type,
        'ab_bc': profile.ab_bc,
        'bc': profile.bc,
        'requires_ab': profile.requires_ab,
        'cross_bc_target': profile.cross_bc_target,
        'cross_bc_direct_call': profile.cross_bc_direct_call,
        'shared_ft': profile.shared_ft,
        'shared_fr': profile.shared_fr,
        'multi_client': profile.multi_client,
        'simple_variant_embedded': profile.simple_variant_embedded,
        'service_support_requirement': profile.service_support_requirement,
        'design_decision_ref': profile.design_decision_ref,
    }


def load_domain_info(root):
    """Load a repository's domain schema: (class_id -> hierarchy, relation defs).

    Returns empty mappings when ``{DOC_DIR}/ontology/schema.json`` is absent or
    unreadable; domain classes/relations only extend the meta ontology.
    """
    import json

    path = Path(root) / "ontology" / "schema.json"
    if not path.is_file():
        return {}, {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}, {}
    if not isinstance(data, dict):
        return {}, {}
    classes = {}
    for class_id, spec in (data.get("classes") or {}).items():
        if isinstance(spec, Mapping) and isinstance(spec.get("hierarchy"), str) and spec["hierarchy"]:
            classes[str(class_id)] = spec["hierarchy"]
    relations = {}
    props = data.get("properties") or {}
    for name, spec in (props.get("relations") or {}).items():
        if isinstance(spec, Mapping) and spec.get("verb"):
            relations[str(spec["verb"])] = dict(spec)
    return classes, relations


def structure(report, path, root, layer, text, selected=True, domain_classes=None, *, legacy_ids=None):
    parsed_meta, body = document.parse_frontmatter(text)
    if not entity_candidate(path,root,parsed_meta):
        return None
    errors=[]
    strict_meta = parsed_meta
    profile = None
    fm=frontmatter.FRONTMATTER_RE.match(text)
    if fm:
        try:
            strict_meta=frontmatter.parse(fm[1])
            profile=parse_ontology_profile(strict_meta, allow_legacy=True, domain_classes=domain_classes)
            from modules.knowledge.federation.identity_contract import validate_declaration
            validate_declaration(path, strict_meta.get('ontology', {}))
            from modules.knowledge.federation.capability_extensions import validate_extensions
            validate_extensions(path, strict_meta.get('ontology', {}))
        except (ValueError, RuntimeError) as exc:
            errors.append(f'frontmatter YAML: {exc}')
    if profile is not None and profile.model_version == 'v1':
        if legacy_ids is not None:
            legacy_ids.add((root, profile.id))
        if selected:
            report.add('structure', 'UNVERIFIED', path, 'structure.migration', profile.migration_notice)
        return None
    profile_values = strict_meta.get('ontology') if isinstance(strict_meta.get('ontology'),dict) else strict_meta
    meta = _profile_meta(profile, layer) if profile is not None and not profile.legacy else strict_meta
    if profile and profile.model_version == "v2" and profile.hierarchy in ("SCN", "BP", "ACT", "BO"):
        meta.update(profile.process_fields)
        meta["model_version"] = profile.model_version
        for field in ("principal_dc", "responsible_role", "independent_rule", "transitions"):
            if field in profile_values:
                meta[field] = profile_values[field]
    def fail(msg):
        errors.append(msg)
    eid=(profile.local_id if profile is not None else profile_values.get('id') or profile_values.get('id') or path.stem)
    hierarchy=(profile.hierarchy if profile is not None else profile_values.get('hierarchy'))
    perspective=(profile.perspective if profile is not None else profile_values.get('perspective'))
    if profile is None:
        for field in document.REQUIRED_FRONTMATTER_FIELDS:
            value = strict_meta.get(field)
            if field=='tags':
                if not isinstance(value,list) or not all(isinstance(x,str) for x in value):
                    fail('tags 必须为字符串数组')
            elif not isinstance(value,str) or not value.strip():
                fail(f'{field} 必须为非空字符串')
    elif profile.legacy:
        if meta.get('type')!=document.hierarchy_to_type(hierarchy):
            fail('type 与 hierarchy 不一致')
        if not isinstance(eid,str) or not eid.startswith(hierarchy+'-') or eid!=path.stem:
            fail('id、hierarchy 与文件名不一致')
        if perspective!=document.hierarchy_to_perspective(hierarchy) or path.relative_to(root).parts[1]!=perspective:
            fail('perspective 与 hierarchy/实体树位置不一致')
        if isinstance(eid,str) and document.hierarchy_first_layer(hierarchy,eid,meta.get('layer_scope'))!=layer:
            fail('实体首次定义层与显式逻辑层不一致')
        if meta.get('layer_scope')!=layer:
            fail('layer_scope 与显式逻辑层不一致')
        tags=meta.get('tags',[])
        if isinstance(tags,list) and (perspective not in tags or hierarchy not in tags):
            fail('tags 必须包含 perspective 与 hierarchy')
        timestamp=meta.get('timestamp')
        if not isinstance(timestamp,str) or not document.ISO8601_RE.fullmatch(timestamp):
            fail('timestamp 必须为 +08:00 ISO8601 字符串')
        else:
            try:
                document.parse_iso8601(timestamp)
            except ValueError:
                fail('timestamp 日期或时间无效')
    else:
        if profile.layer_scope != layer:
            fail(f'实体首次定义层应为 {profile.layer_scope}，当前为 {layer}')
        if eid != path.stem:
            fail('id 局部身份与文件名不一致')
        rel_parts=path.relative_to(root).parts
        if len(rel_parts)<2 or rel_parts[1]!=perspective:
            fail('perspective 与实体树位置不一致')
    clean=prose_only(body,keep_inline_code=True)
    headings=re.findall(r'^# (.*?)\s*$',clean,re.M)
    if headings != [meta.get('title')]:
        fail('必须有与 title 一致的唯一 H1')
    if re.findall(r'^## (.*?)\s*$',clean,re.M)!=list(document.REQUIRED_SECTIONS):
        fail('正文必须有三个有序中文 H2（关系、跨视角、详细说明）')
    if not re.search(r'<!-- markdownlint-disable-next-line MD025 -->\r?\n# ',body):
        fail('H1 前缺少 MD025 单行豁免')
    edges,declarations=relations.parse(body,prose_only)
    record={'id': profile.id if profile is not None and not profile.legacy else (eid if isinstance(eid,str) and eid else path.stem),
            'local_id': profile.local_id if profile is not None and not profile.legacy else (eid if isinstance(eid,str) and eid else path.stem),
            'profile':profile,'legacy':bool(profile and profile.legacy),
            'meta':meta,'path':path,'edges':edges,'declarations':declarations,
            'valid':not errors,'selected':selected,'root':root,'layer':layer,'body':body}
    if selected:
        if errors:
            for error in errors:
                report.add('structure','FAIL',path,'structure.profile',error)
        else:
            evidence='Profile v2、类型映射、逻辑层、完整身份与三段正文通过' if profile is not None and not profile.legacy else '九字段、类型映射、显式逻辑层、文件名与三段正文通过'
            report.add('structure','PASS',path,'structure.profile',evidence)
    return record


PARENT = {'application':'system','system':'business','business':'enterprise'}
CHILD = {v:k for k,v in PARENT.items()}


def read_records(root, layer, snapshot, domain_classes=None, *, legacy_ids=None):
    # Reuse structural classification, including invalid entities. Never infer ownership from folders.
    probe=Report(); probe.snapshot=snapshot
    rows=[]
    paths=list(document.iter_bundle_markdown_files(root/'knowledge'))
    snapshot.inventory(root/'knowledge',paths)
    for path in paths:
        if path.is_symlink():
            raise ValueError(f'实体软链未核实: {path}')
        text=snapshot.read(path)
        row=structure(probe,path,root,layer,text,False,domain_classes,legacy_ids=legacy_ids)
        if row:
            rows.append(row)
    return rows


class World:
    def __init__(self, root, layer, consumers=(), snapshot=None, *, allow_unconfigured=False, visible_roots=None):
        self.root=Path(root).resolve()
        self.restricted = False
        allowed = None if visible_roots is None else {Path(p).resolve() for p in visible_roots}
        if allowed is not None and self.root not in allowed:
            raise PermissionError("查询起点不可见")
        self.snapshot=snapshot or Snapshot()
        self.legacy_ids = set()
        self.records=[]; self.coverage=[]; self.issues=[]; self.entries={}; self.revisions={}
        self.consumer_roots=set(); self.bad_dependencies=set(); self.dependencies={}
        self.readable=set(); self.parents={}; self.layers={}; self.dependency_layers={}
        pending=[(self.root,layer,True)]+[(Path(p).resolve(),None,True) for p in consumers]
        scanned=set(); expanded=set(); processed_entries=set()
        while pending:
            doc,expected,consumer=pending.pop(0)
            if allowed is not None and doc not in allowed:
                self.restricted = True
                continue
            if expected and doc in self.layers and self.layers[doc]!=expected:
                self.issue(doc,'FAIL',f'登记层 {expected} 与目标配置层 {self.layers[doc]} 不一致')
                continue
            if consumer: self.consumer_roots.add(doc)
            if (doc,consumer) in expanded:
                continue
            expanded.add((doc,consumer))
            if doc not in scanned:
                scanned.add(doc)
                try:
                    if not doc.is_dir():
                        raise OSError(f'外库不可读: {doc}')
                    has_config=any((p/'.docsconfig').is_file() for p in (doc,*doc.parents))
                    if not has_config and allow_unconfigured and doc==self.root:
                        actual=expected
                    else:
                        ctx=resolve(doc,str(doc),expected,self.snapshot)
                        if doc!=self.root and ctx['knowledge_type']!='meta' and Path(ctx['doc_dir']).resolve()!=doc:
                            raise ValueError('登记 dir 与目标 DOC_DIR 不一致')
                        actual=ctx['layer']
                        self.revisions[str(doc)]=ctx['source_revision']
                    self.layers[doc]=actual
                    text=self.snapshot.observe_optional(doc/'knowledge-links.yaml')
                    entries=parse_entries(text) if text else []
                    self.entries[doc]=entries
                    _domain_classes, _domain_relations = load_domain_info(doc)
                    self.records.extend(read_records(doc,actual,self.snapshot,_domain_classes,legacy_ids=self.legacy_ids))
                    self.readable.add(doc)
                    self.coverage.append({'root':str(doc),'layer':actual,'status':'PASS'})
                except (OSError,UnicodeError,ValueError,RuntimeError) as exc:
                    status='UNVERIFIED' if isinstance(exc,(OSError,UnicodeError)) else 'FAIL'
                    self.issue(doc,status,str(exc))
                    self.coverage.append({'root':str(doc),'layer':expected,'status':status})
                    continue
            if doc not in self.readable:
                continue
            for entry_number,entry in enumerate(self.entries[doc]):
                typ=entry['type']
                if typ=='meta' or (typ=='child' and not consumer):
                    continue
                if (doc,entry_number) in processed_entries:
                    continue
                processed_entries.add((doc,entry_number))
                try:
                    base=links.resolve_link_path(doc,entry.get('path',''))
                    target=(base/entry.get('dir','')).resolve()
                    if not contained(target,base) or Path(entry.get('dir','')).is_absolute():
                        raise ValueError('登记 dir 越出仓库')
                    if allowed is not None and target not in allowed:
                        self.restricted = True
                        continue
                    self.snapshot.observe_optional(base/'.docsconfig')
                    expected_layer=entry.get('target_layer') if typ=='dependency' else (PARENT if typ=='parent' else CHILD).get(self.layers[doc])
                    if not expected_layer:
                        raise ValueError(f'{self.layers[doc]} 不允许 {typ}')
                    if typ=='parent': self.parents[doc]=target
                    if typ=='dependency':
                        for eid in entry['entity_ids']:
                            key=(doc,eid)
                            if key in self.dependencies:
                                self.bad_dependencies.add(key)
                                self.issue(doc,'FAIL',f'重复 dependency 身份映射: {eid}')
                            self.dependencies[key]=target
                            self.dependency_layers[key]=expected_layer
                            _leaf = eid.rsplit('/',1)[-1]
                            _scope = next(((r.get('meta') or {}).get('layer_scope') for r in self.records if r['id']==_leaf), None)
                            if document.hierarchy_first_layer(_leaf.split('-',1)[0],_leaf,_scope)!=expected_layer:
                                self.bad_dependencies.add(key)
                                self.issue(doc,'FAIL',f'{eid} 首次定义层与 target_layer 不一致')
                    if target in self.layers and self.layers[target]!=expected_layer:
                        raise ValueError('登记层与目标配置层不一致')
                    pending.append((target,expected_layer,consumer and typ=='child'))
                except (OSError,UnicodeError,ValueError,RuntimeError) as exc:
                    self.issue(doc,'FAIL',str(exc))
        for entry in self.coverage:
            entry['purpose']='consumer' if Path(entry['root']) in self.consumer_roots else 'lookup'
        self.catalog=Catalog(self.records,self.owner_candidates)

    def issue(self,root,status,evidence):
        self.issues.append({'root':str(root),'status':status,'evidence':evidence})

    def scope(self, source, identity):
        root=source['root']
        key=(root,identity)
        if key in self.bad_dependencies:
            return set(),'dependency 重复或层级冲突'
        scope={root}; current=root
        while current in self.parents and self.parents[current] not in scope:
            current=self.parents[current]; scope.add(current)
        if key in self.dependencies: scope.add(self.dependencies[key])
        # Downward references are resolved only inside declared consumer traversal coverage.
        scope.update(self.consumer_roots)
        if key in self.dependencies:
            destination=self.dependencies[key]
            if destination not in self.readable or self.layers.get(destination)!=self.dependency_layers[key]:
                return set(),'登记目标库不可读或配置层未核实；不回退其他库'
            scope={destination}
        return scope,None

    def owner_candidates(self, source, identity, candidates):
        scope,error=self.scope(source,identity)
        return [] if error else [r for r in candidates if r['root'] in scope]

    def target(self, source, identity):
        root=source['root']; key=(root,identity)
        scope,error=self.scope(source,identity)
        if error: return None,'UNVERIFIED',error
        if any((doc, identity) in self.legacy_ids for doc in scope):
            return None, 'FAIL', 'v1 只读目标，迁移前禁止引用'
        candidates=[r for r in self.catalog.records if r['root'] in scope and
                    (r.get('id')==identity if '/' in identity else r['id']==identity)]
        if len(candidates)==1:
            row=candidates[0]
            result=self.catalog.resolve(row.get('id') or identity)
            if result[1]=='PASS': return result
        if not candidates:
            leaf = identity.rsplit('/',1)[-1]
            if 'TBD' in leaf.split('-'):
                return None,'UNVERIFIED','显式 TBD 占位目标未核实'
            scope_by_id={r['id']:(r.get('meta') or {}).get('layer_scope') for r in self.catalog.records}
            target_layer=document.hierarchy_first_layer(kind(identity, scope_by_id),identity,scope_by_id.get(identity.rsplit('/',1)[-1]))
            expected=self.dependencies.get(key)
            if expected and expected not in self.readable:
                return None,'UNVERIFIED','登记目标库不可读或配置未核实'
            if target_layer==self.layers.get(root) or (expected and expected in self.readable) or any(self.layers.get(r)==target_layer for r in scope if r in self.readable):
                return None,'FAIL','可读声明范围内未找到目标'
        return None,'UNVERIFIED','声明范围内目标不唯一、归属未核实或来源未覆盖'

    def consumption(self):
        result=[]; seen=set()
        for row in self.records:
            if row['root'] not in self.consumer_roots or kind(row['id'])!='SC': continue
            for verb,target,_ in row['edges']:
                if verb!='uses_to' or kind(target)!='SC': continue
                key=(str(row['path']),target)
                if key in seen: continue
                seen.add(key)
                dest,status,evidence=self.target(row,target)
                if not row['valid']:
                    status='UNVERIFIED'; evidence='消费声明实体结构未通过'
                result.append({'source':row['id'],'target':target,'source_path':str(row['path']),
                               'target_path':str(dest['path']) if dest else None,
                               'status':status,'evidence':evidence,'derived':True})
        return result


def for_bundle(root, layer=None, consumers=(), *, visible_roots=None):
    """Adapter for existing generators; use configuration or declared entity metadata, never folder names."""
    root=Path(root).resolve()
    if layer is None:
        cfg=next((p/'.docsconfig' for p in (root,*root.parents) if (p/'.docsconfig').is_file()),None)
        if cfg:
            configured=links._config_values(cfg).get('KNOWLEDGE_TYPE')
            if configured!='meta': layer=configured
        if layer is None:
            layers=set()
            for path in document.iter_bundle_markdown_files(root/'knowledge'):
                if path.is_symlink(): continue
                meta,_=document.parse_frontmatter(path.read_text(encoding='utf-8'))
                if meta.get('id') and meta.get('layer_scope'): layers.add(meta['layer_scope'])
            if len(layers)==1: layer=next(iter(layers))
    return World(root,layer,consumers,allow_unconfigured=True,visible_roots=visible_roots)

"""Shared read-only engine. Every conclusion carries a rule, evidence and coverage."""
from pathlib import Path
import hashlib
import importlib.util
import re
from urllib.parse import unquote, urlsplit, urlunsplit

from .context import AGENT, contained, git_info, resolve, rule_baseline
from . import document, links, relations
from .markdown_text import markdown_anchors, markdown_body, markdown_links, prose_only
from .ontology_identity import resolve_entity_identity
from .read_model import Report, World, entity_candidate, structure


_RUN_CHECKS = False
_RUNNER_PARTS = ("modules", "platform", "validation", "engine", "__init__.py")
_STATUS_RANK = {"fail": 0, "incomplete": 1, "pass": 2}
_LEGACY_STATUS = {"FAIL": "fail", "PASS": "pass"}


def _validation_runner():
    """从当前文件向上查找校验编排，不使用固定父目录层数。"""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent.joinpath(*_RUNNER_PARTS)
        if candidate.is_file():
            return candidate
    return None


def _load_run_checks():
    global _RUN_CHECKS
    if _RUN_CHECKS is not False:
        return _RUN_CHECKS
    path = _validation_runner()
    if path is None:
        _RUN_CHECKS = None
        return None
    spec = importlib.util.spec_from_file_location("platform_validation_runner", path)
    if spec is None or spec.loader is None:
        _RUN_CHECKS = None
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _RUN_CHECKS = module.run_checks
    return _RUN_CHECKS


def _module_root(runner):
    """Return the directory whose manifest declares the public checkers."""
    current = runner.parent
    if (current / "manifest.yaml").is_file():
        return current
    if current.name == "src":
        current = current.parent
    return current


def _checker(report, domain, name):
    def run():
        chosen = None
        for item in report.checks:
            if item.get("domain") != domain:
                continue
            status = _LEGACY_STATUS.get(item.get("status"), "incomplete")
            projected = {
                "check": name,
                "status": status,
                "location": str(item.get("object", "")),
                "reason": str(item.get("evidence", "")),
            }
            if chosen is None or _STATUS_RANK[status] < _STATUS_RANK[chosen["status"]]:
                chosen = projected
        if chosen is None:
            return {"check": name, "status": "incomplete", "location": "", "reason": "未执行"}
        return chosen
    return run


def _orchestrate(report):
    run_checks = _load_run_checks()
    if run_checks is None:
        return None
    runner = _validation_runner()
    module_root = _module_root(runner)
    if not (module_root / "manifest.yaml").is_file():
        return None
    return run_checks(
        {"required": [], "root": module_root},
        {
            "structure": _checker(report, "structure", "structure"),
            "relations": _checker(report, "relations", "relations"),
        },
    )


def path_check(report,e,catalog=None):
    if not e['valid'] or not e['selected']:
        return
    hierarchy=e['meta']['hierarchy']
    clean=prose_only(e['body'],keep_inline_code=True)
    for label,href in re.findall(r'\[([^\]]+)\]\(([^)]+)\)',clean):
        ids=relations.ID.findall(label)
        if len(ids)!=1 or not any(t==ids[0] for v,t,section in e['edges']):
            continue
        destination=urlsplit(href)
        if destination.scheme in ('http','https'):
            plain=urlunsplit((destination.scheme,destination.netloc,destination.path,'',''))
            try:
                matched=next(((parent,base) for parent,base in links.collect_web_bases(e['root']) if plain.startswith(base+'/')),None)
                if not matched:
                    report.add('relations','UNVERIFIED',e['path'],'relations.link_identity','HTTP 目标不在已核实父链')
                    continue
                parent,base=matched
                target=(parent.local_doc_root()/unquote(plain[len(base)+1:])).resolve()
                if not contained(target,parent.local_doc_root().resolve()): continue
            except (OSError,UnicodeError,ValueError):
                report.add('relations','UNVERIFIED',e['path'],'relations.link_identity','父链不可读')
                continue
        elif destination.scheme:
            continue
        else:
            target=((e['root']/unquote(destination.path).lstrip('/')) if destination.path.startswith('/') else e['path'].parent/unquote(destination.path)).resolve()
            if not contained(target,e['root']): continue
        if target.is_file():
            try:
                target_meta,_=document.parse_frontmatter(report.snapshot.read(target))
                target_row=next((r for r in catalog.records if r['path']==target),None) if catalog else None
                if target_row and target_row['identity_status']!='PASS':
                    report.add('relations','UNVERIFIED',e['path'],'relations.link_identity',target_row['identity_evidence'])
                    continue
                target_id=target_row.get('id') if target_row else target_meta.get('id') or target_meta.get('id')
                resolved=catalog.resolve(ids[0])[0] if catalog else None
                if target_id!=ids[0] and (not resolved or resolved['path']!=target):
                    report.add('relations','FAIL',e['path'],'relations.link_identity',f'{ids[0]} 显示身份与目标文件 id 不一致')
            except (OSError,UnicodeError):
                pass  # Reference read diagnostics are emitted by references().
    profile=e.get('profile')
    if profile is not None and not profile.legacy:
        try:
            identity=resolve_entity_identity(profile,e['layer'],e['path'].relative_to(e['root']))
        except (ValueError, RuntimeError) as exc:
            report.add('structure','UNVERIFIED',e['path'],'structure.layout',str(exc))
            return
        if identity.status!='PASS':
            report.add('structure','UNVERIFIED' if identity.status != 'FAIL' else 'FAIL',
                       e['path'],'structure.layout',identity.evidence)
        else:
            report.add('structure','PASS',e['path'],'structure.layout',identity.evidence)
        return
    if hierarchy in ('MS','AS','API') and e.get('identity_status')!='PASS':
        return
    if hierarchy=='MS':
        relative=e['path'].relative_to(e['root']).as_posix()
        local=e.get('local_id') or e['id']
        app=e['id'].split('/')[0]
        if relative==f'knowledge/application/{local}.md' or e['path'].parent.name==app:
            return  # 已核实归属、无重复身份的旧扁平落点只读兼容。
    if hierarchy=='API':
        full=e['id']; app,ms,_=full.split('/')
        local=e.get('local_id') or full.rsplit('/', 1)[-1]
        actual=e['path'].relative_to(e['root']).as_posix()
        expected=document.entity_relpath('application',local,path_parent=f'{app}/{ms}',bundle='application')
        legacy=f'knowledge/application/{ms}/{local}.md'
        if actual not in (expected,legacy):
            report.add('structure','FAIL',e['path'],'structure.layout',f'API 目录与已核实归属不一致，应为 {expected}（兼容旧路径 {legacy}）')
        return
    rel=e['path'].relative_to(e['root']).as_posix()
    if document.legacy_enterprise_path(rel, e['id'], e['layer']):
        return  # Historical directories do not establish responsibility.
    # Physical chain is checked as layout only, never asserted as verified identity.
    parts=rel.split('/')[2:-1]
    if parts and parts[-1]==(e.get('local_id') or e['id']):
        parts=parts[:-1]
    path_parent='/'.join(p for p in parts if re.match(r'^[A-Z]+-',p)) or None
    declared = [t for v,t,s in e['edges'] if v=='parent'] or [t for v,t,s in e['edges'] if v=='implements_to']
    if declared and path_parent:
        # Only compare the host type that actually owns this nested path.
        last=path_parent.rsplit('/',1)[-1]
        same_type=[t for t in declared if relations.kind(t)==relations.kind(last)]
        if same_type and last not in same_type:
            report.add('structure','FAIL',e['path'],'structure.layout','目录宿主与正文 parent/implements_to 不一致')
    try:
        expected=document.entity_relpath(e['meta']['perspective'],e.get('local_id') or e['id'],path_parent=path_parent,bundle=e['layer'])
        if expected!=rel:
            report.add('structure','FAIL',e['path'],'structure.layout',f'目录应为 {expected}')
    except ValueError as exc:
        report.add('structure','FAIL',e['path'],'structure.layout',str(exc))


def references(report,path,root,text):
    for href in markdown_links(text):
        url=urlsplit(href)
        if url.scheme in ('http','https'):
            # Only entity-style links within knowledge are federation references.
            if 'knowledge' not in path.relative_to(root).parts or '/knowledge/' not in url.path:
                report.add('references','UNVERIFIED',path,'references.remote',f'离线未读取 {href}')
                continue
            plain=urlunsplit((url.scheme,url.netloc,url.path,url.query,''))
            try:
                error=links.validate_http_href(root,plain)
                bases=links.collect_web_bases(root)
            except (OSError,ValueError,RuntimeError) as exc:
                report.add('references','FAIL',path,'references.http_form',str(exc)); continue
            if error:
                report.add('references','FAIL',path,'references.http_form',error); continue
            report.add('references','PASS',path,'references.http_form',href)
            matched=next(((parent,base) for parent,base in bases if plain.startswith(base+'/')),None)
            if matched:
                parent,base=matched
                external=parent.local_doc_root()
                target=(external/unquote(plain[len(base)+1:])).resolve()
                if not contained(target,external.resolve()):
                    report.add('references','FAIL',path,'references.boundary',href)
                elif not external.is_dir():
                    report.add('references','UNVERIFIED',path,'references.target',f'外库不可读: {external}')
                else:
                    check_target(report,path,target,unquote(url.fragment))
            continue
        if url.scheme or href.startswith('//'):
            report.add('references','NOT_APPLICABLE',path,'references.nonlocal',href); continue
        raw=unquote(url.path)
        target=((root/raw.lstrip('/')) if raw.startswith('/') else path.parent/raw).resolve() if raw else path
        allowed_meta = {str((AGENT/'modules/knowledge/instance/contracts/perspective-meta.md').resolve())}
        if str(target) in allowed_meta:
            check_target(report,path,target,unquote(url.fragment)); continue
        is_knowledge = path.relative_to(root).parts[0]=='knowledge'
        allowed_root = root/'knowledge' if is_knowledge else Path(report.context['repo'])
        if not is_knowledge and contained(target,AGENT):
            check_target(report,path,target,unquote(url.fragment)); continue
        if not contained(target,allowed_root):
            report.add('references','FAIL',path,'references.boundary',f'knowledge 不得引用外部文档: {href}'); continue
        check_target(report,path,target,unquote(url.fragment))


def check_target(report,source,target,anchor):
    if not target.exists():
        report.add('references','FAIL',source,'references.target',f'必需引用不存在: {target}'); return
    try:
        if target.is_file():
            if target.suffix=='.md':
                text=report.snapshot.read(target)
                if anchor and anchor not in markdown_anchors(text):
                    report.add('references','FAIL',source,'references.anchor',f'{target}#{anchor}'); return
            else:
                report.snapshot.files.setdefault(str(target),hashlib.sha256(target.read_bytes()).hexdigest())
        report.add('references','PASS',source,'references.target',f'{target}'+('#'+anchor if anchor else ''))
    except (OSError,UnicodeError) as exc:
        report.add('references','UNVERIFIED',source,'references.read',str(exc))


def federation_snapshot(report, root):
    """Capture inputs before helpers read them; retain absent paths to detect later creation."""
    report.context['external_revisions'] = {}
    pending=[root]
    visited=set()
    while pending:
        current=pending.pop()
        if current in visited:
            continue
        visited.add(current)
        cfg=next((p/'.docsconfig' for p in (current,*current.parents) if (p/'.docsconfig').is_file()),None)
        if cfg:
            report.snapshot.read(cfg)
            values=links._config_values(cfg)
            home=Path(values.get('AGENT_ROOT','')).expanduser()
            report.snapshot.observe_optional(home/values.get('AGENT_DIR','')/'configs')
        text=report.snapshot.observe_optional(current/'knowledge-links.yaml')
        if text is None:
            continue
        entries=links._parse_link_entries(text)
        parents=[entry for entry in entries if entry.get('type')=='parent']
        if len(parents)>1:
            report.add('context','FAIL',current,'context.federation','联邦只能登记一个 parent')
            continue
        for entry in parents:
            try:
                base=links.resolve_link_path(current,entry.get('path',''))
                report.snapshot.observe_optional(base/'.docsconfig')
                doc=(base/entry.get('dir','')).resolve()
                if not contained(doc,base.resolve()):
                    raise ValueError('parent dir 越出登记仓库')
                report.context['external_revisions'][str(base)]=git_info(base) if base.is_dir() else {'commit':None,'version':None}
                if doc.is_dir():
                    pending.append(doc)
                else:
                    report.add('context','UNVERIFIED',doc,'context.federation','外库不可读')
            except (OSError,ValueError,RuntimeError) as exc:
                report.add('context','FAIL',current,'context.federation',str(exc))


def validate(start, bundle=None, layer=None, files=(), scopes=(), consumers=(), move_identity=None, to_owner=None):
    report=Report()
    try:
        report.context=resolve(start,bundle,layer,report.snapshot)
        report.context['rules']=rule_baseline(report.snapshot)
        report.snapshot.read(report.context['config'])
        root=Path(report.context['bundle'])
        report.context['selection']={'files':list(map(str,files)),'scopes':list(map(str,scopes)),
                                     'partial':bool(files or scopes),'excluded':['隐藏目录','目录软链']}
        selected_paths=[]
        for value in files:
            p=Path(value)
            p=(Path.cwd()/p if not p.is_absolute() else p).resolve()
            if not contained(p,root) or not p.is_file() or p.suffix!='.md' or any(part.startswith(".") for part in p.relative_to(root).parts):
                raise ValueError(f'--file 不存在、越界或不是允许的 Markdown: {value}')
            selected_paths.append(p)
        scoped=[]
        for value in scopes:
            p=(root/value).resolve()
            if not contained(p,root) or not p.is_dir() or any(part.startswith(".") for part in p.relative_to(root).parts):
                raise ValueError(f'--scope 不存在或越界: {value}')
            scoped.append(p)
    except (OSError,UnicodeError,ValueError,RuntimeError) as exc:
        report.add('context','FAIL',start,'context.config',str(exc))
        _orchestrate(report)
        return report.finish()
    report.add('context','PASS',root,'context.config','配置、逻辑层及范围已解析')
    try:
        federation_snapshot(report,root)
    except (OSError,UnicodeError,ValueError) as exc:
        report.add('context','UNVERIFIED',root,'context.federation_read',str(exc))
    entities=[]; selected=[]
    paths=sorted(document.iter_bundle_markdown_files(root))
    report.snapshot.inventory(root,paths)
    from .read_model import load_domain_info
    domain_classes, domain_relations = load_domain_info(root)
    for path in paths:
        if path.is_symlink():
            report.add('context','UNVERIFIED',path,'coverage.symlink','不读取文件软链'); continue
        chosen=not(files or scopes) or path.resolve() in selected_paths or any(contained(path.resolve(),s) for s in scoped)
        try:
            text=report.snapshot.read(path)
            record=structure(report,path,root,report.context['layer'],text,chosen,domain_classes)
            if record:
                entities.append(record)
            if chosen:
                selected.append(path)
                references(report,path,root,text)
        except (OSError,UnicodeError,ValueError,RuntimeError) as exc:
            report.add('structure','FAIL',path,'structure.read',str(exc))
    if not selected:
        report.add('context','UNVERIFIED',root,'coverage.empty','没有可校验文件，不代表知识库通过')
    for requested in selected_paths:
        if requested not in selected:
            report.add('context','FAIL',requested,'coverage.selection','指定文件未被扫描（隐藏/软链/排除范围）')
    report.context['objects']=[{'path':str(e['path']),'id':e['id'],'nature':'template/example' if report.context['knowledge_type']=='meta' or 'EXAMPLE' in e['id'] or isinstance(e['meta'].get('tags'),list) and 'example' in e['meta']['tags'] else 'business','selected':e['selected']} for e in entities]
    from .identity import Catalog
    world=World(root,report.context['layer'],consumers,report.snapshot)
    local={e['path']:e for e in entities}
    world.records=[local.get(e['path'],e) for e in world.records]
    present={e['path'] for e in world.records}
    world.records.extend(e for e in entities if e['path'] not in present)
    world.catalog=Catalog(world.records,world.owner_candidates)
    report.context['coverage']=world.coverage
    report.context['external_revisions'].update(world.revisions)
    report.context['identities']=world.catalog.public()
    for issue in world.issues:
        report.add('context',issue['status'],issue['root'],'context.federation',issue['evidence'])
    for e in entities:
        report.add('identity',e['identity_status'],e['path'],'identity.resolved',e['identity_evidence'])
        path_check(report,e,world.catalog)
    for identity,rows in world.catalog.duplicates().items():
        report.add('identity','FAIL',identity,'identity.local_unique',f'已读范围有多个 SSOT: {[str(r["path"]) for r in rows]}')
    report.add('identity','UNVERIFIED',root,'identity.federation_unique','仅核对实际读取范围；未证明全联邦覆盖')
    # Canonicalize references only after ownership is uniquely resolved in the read set.
    for row in world.records:
        row['raw_edges']=list(row['edges'])
        canonical=[]
        for verb,target,section in row['edges']:
            resolved,status,_=world.target(row,target)
            canonical.append((verb,resolved['id'] if status=='PASS' else target,section))
        row['edges']=canonical
    def resolve_target(eid,index,source):
        return world.target(source,eid)
    relations.check(report,world.records,resolve_target,lambda k:document.hierarchy_to_perspective('BSD' if k.startswith('BSD') else k), domain_classes=domain_classes, domain_relations=domain_relations)
    from . import product_landscape
    product_landscape.check(report, world, selected)
    report.context['consumption']=world.consumption()
    for edge in report.context['consumption']:
        report.add('relations',edge['status'],edge['source_path'],'relations.consumption',f'{edge["source"]} → {edge["target"]}: {edge["evidence"]}')
    if move_identity or to_owner:
        from .migration import preview
        report.context['migration']=preview(world,move_identity,to_owner)
        for blocker in report.context['migration']['blockers']:
            report.add('identity','UNVERIFIED',move_identity,'migration.blocked',blocker)
    # ADR-001：不再扫描/整合独立 EVID 登记；过程核对不进统一报告 evidence 域。
    report.context['evidence']={'records':[],'issues':[],'note':'正文证据段与来源身份已废止（ADR-001）'}
    _orchestrate(report)
    return report.finish()


def render(result):
    lines=[f'统一知识校验: {result["status"]}',f'逻辑层: {result["context"].get("layer","未解析")}']
    for item in result['checks']:
        if item['status']!='PASS':
            lines.append(f'[{item["status"]}] {item["domain"]} {item["rule"]} {item["object"]}: {item["evidence"]}')
    lines.append('；'.join(f'{k}={v}' for k,v in result['summary'].items()))
    if result['status']=='INCOMPLETE':
        lines.append('仅报告已执行范围；仍有待核实/未执行项，不能宣称整体通过。')
    return '\n'.join(lines)

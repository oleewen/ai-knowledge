"""Deterministic relationship rules from entity-relations, governance and perspective meta."""
import re

INVERSE = {'parent':'children','implements_to':'implemented_by','maps_to':'mapped_by',
           'supports_to':'supported_by','uses_to':'used_by','depends_to':'depended_by'}
INVERSE.update({v:k for k,v in list(INVERSE.items())})
FORWARD = {
 'parent': [('BSD1','BD'),('BSD2','BSD1'),('BSD3','BSD2'),('BSP','BP')],
 'implements_to': [('CAP','VC'),('BC','BSD3'),('AGG','BC'),('AB','AGG'),('PD','PL'),('PM','PD'),('FT','PM'),('FR','FT'),('UC','FR'),('BR','FR'),('BP','SLN'),('BSP','PD'),('SYS','SLN'),('APP','SYS'),('MS','APP'),('API','MS'),('DS','MDG'),('ENT','DS'),('TBL','ENT'),('TS','TPL'),('MW','TS'),('CMP','MW')],
 'maps_to': [('BL','BSD1'),('BSD1','CAP'),('PL','BL'),('SLN','PL'),('PD','BSD2'),('BS','BSD2'),('SYS','PD'),('PM','BC'),('API','UC'),('UC','AB'),('MS','AGG'),('ENT','AGG')],
 'supports_to': [('BD','VC'),('APP','BC'),('API','FT')],
 'uses_to': [('PD','MDG'),('PD','TS'),('PD','SYS'),('APP','DS'),('APP','MW'),('MS','ENT'),('MW','DS')],
 'depends_to': [('PM','PM')],
}
ALLOWED = {verb:set(edges) for verb,edges in FORWARD.items()}
for verb, edges in FORWARD.items():
    ALLOWED[INVERSE[verb]] = {(b,a) for a,b in edges}
# 跨层回写禁则：上层不得登记下层首次定义实体
ALLOWED['implemented_by'].discard(('SLN','SYS'))
ALLOWED['implemented_by'].discard(('PD','PM'))
ALLOWED['implemented_by'].discard(('MDG','DS'))
ALLOWED['implemented_by'].discard(('TS','MW'))
ALLOWED['implemented_by'].discard(('TPL','TS'))
ALLOWED['implemented_by'].discard(('MS','API'))
ALLOWED['implemented_by'].discard(('ENT','TBL'))
ALLOWED['mapped_by'].discard(('PD','SYS'))
ALLOWED['children'].discard(('BSD2','BSD3'))
ALLOWED['children'].discard(('BSD1','BSD2'))
# 跨层单侧正向：校验不要求上层反向
CROSS_LAYER_ONESIDE = {
    ('PM','implements_to','PD'),
    ('SYS','implements_to','SLN'),
    ('SYS','maps_to','PD'),
    ('DS','implements_to','MDG'),
    ('MW','implements_to','TS'),
    ('TS','implements_to','TPL'),
    ('BSD3','parent','BSD2'),
    ('BSD2','parent','BSD1'),
    ('APP','supports_to','BC'),
    ('API','supports_to','FT'),
}
CROSS_LAYER_BACKWRITE = {('MS','implemented_by','API'), ('ENT','implemented_by','TBL')}
LAYER_CROSS = 'LAYER_CROSS'
REQUIRED = {'VC':[], 'CAP':['implements_to'], 'BD':['children'], 'BSD1':['parent'],
 'BL':['maps_to','mapped_by'],'BSD2':['parent'],'BS':['maps_to'],'BSD3':['parent'],
 'BC':['implements_to','implemented_by'],'AGG':['implements_to','implemented_by'],'AB':['implements_to'],
 'PL':['maps_to'],'PD':['implements_to','maps_to','implemented_by'],'BP':['implements_to'],
 'BSP':['parent','implements_to'],'PM':['implements_to','implemented_by'],
 'FT':['implements_to','implemented_by'],'FR':['implements_to','implemented_by'],
 'UC':['implements_to'],'BR':['implements_to'],'SLN':['maps_to','implemented_by'],
 'SYS':['implements_to','implemented_by'],'APP':['implements_to','implemented_by'],
 'MS':['implements_to'],'API':['implements_to'],
 'MDG':[],'DS':['implements_to','implemented_by'],
 'ENT':['implements_to'],'TBL':['implements_to'],
 'TPL':[],'TS':['implements_to'],'MW':['implements_to'],'CMP':['implements_to']}
ONE_TO_ONE = {('BL','maps_to','BSD1'),('BSD1','maps_to','CAP'),('PL','maps_to','BL'),
              ('PD','maps_to','BSD2'),('BS','maps_to','BSD2'),('SYS','maps_to','PD'),
              ('SLN','maps_to','PL'),('BP','implements_to','SLN')}
ID = re.compile(r'(?<![\w-])(?:[A-Z]+-[A-Za-z0-9_][A-Za-z0-9_-]*)(?:/[A-Z]+-[A-Za-z0-9_][A-Za-z0-9_-]*)*(?![\w-])')


_SCOPE_TO_BSD_KIND = {'company': 'BSD1', 'solution': 'BSD2', 'system': 'BSD3'}


def kind(eid, scope_by_id=None):
    """实体类型。BSD 层级按 ID 后缀 > layer_scope > 默认 L1。"""
    eid = eid.rsplit('/',1)[-1]
    prefix = eid.split('-',1)[0]
    if prefix == 'BSD':
        if eid.endswith('-L3'):
            return 'BSD3'
        if eid.endswith('-L2'):
            return 'BSD2'
        if scope_by_id and eid in scope_by_id:
            return _SCOPE_TO_BSD_KIND.get(scope_by_id[eid], 'BSD1')
        return 'BSD1'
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


def check(report, entities, resolve_target, perspective):
    index = {}
    scope_by_id = {}
    for e in entities:
        index.setdefault(e.get('full_id',e['id']),[]).append(e)
        _scope = (e.get('meta') or {}).get('layer_scope')
        if _scope:
            scope_by_id[e['id']] = _scope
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
        for required in REQUIRED.get(src,[]):
            values = [t for v,t,s in edges if v==required]
            add('PASS' if values else 'FAIL','relations.required',f'{required}: {len(values)} 个目标')
        for verb in e['declarations']:
            if verb not in ALLOWED:
                add('FAIL','relations.verb',f'未知或退役关系字段 {verb}')
        if src in ('MS','API') and e.get('identity_status')!='PASS':
            add('UNVERIFIED','relations.scoped_identity','完整宿主身份未核实')
            continue
        for verb,target,section in edges:
            dst = kind(target, scope_by_id)
            if (src,verb,dst) in CROSS_LAYER_BACKWRITE:
                add('FAIL','relations.cross_layer_backwrite',f'不允许跨层回写 {src}.{verb} → {dst}')
                continue
            if (src,dst) not in ALLOWED.get(verb,set()):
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
            if (src,verb,dst) in CROSS_LAYER_ONESIDE:
                add(LAYER_CROSS,'relations.reverse','跨层单向关系；由下层单侧维护，上层不回写')
            else:
                reverse = any(v==INVERSE[verb] and t==e.get('full_id',e['id']) for v,t,s in target_entity['edges'])
                add('PASS' if reverse else 'FAIL','relations.reverse',f'{target}.{INVERSE[verb]} → {e["id"]}')
        # A scalar parent and composition target have at most one host.
        for verb in ('parent','implements_to'):
            targets = set(t for v,t,s in edges if v==verb)
            add('FAIL' if len(targets)>1 else 'PASS','relations.cardinality',f'{verb} 宿主数量 {len(targets)}，上限 1')
        for sk,verb,tk in ONE_TO_ONE:
            if src != sk:
                continue
            targets = set(t for v,t,s in edges if v==verb and kind(t, scope_by_id)==tk)
            add('FAIL' if len(targets)>1 else 'PASS','relations.cardinality',f'{verb} → {tk} 数量 {len(targets)}，上限 1')
    # Inspect all read entities for the reverse side of a 1:1 edge, even in a selected batch.
    for e in entities:
        if not e['valid']:
            continue
        for verb,target,section in e['edges']:
            key=(kind(e['id'], scope_by_id),verb,kind(target, scope_by_id))
            if key in ONE_TO_ONE:
                incoming.setdefault((key,target),set()).add(e.get('full_id',e['id']))
    for (key,target), sources in incoming.items():
        if len(sources)>1:
            report.add('relations','FAIL',target,'relations.cardinality',f'{key}: 多个入边 {sorted(sources)}')
    report.add('relations','UNVERIFIED',report.context['bundle'],'relations.federation_coverage','未覆盖整个联邦的入边与反向完整性；本地检查不能证明全局结论')

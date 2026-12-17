"""Evidence-based scoped identities. Physical paths are never ownership evidence."""
from collections import defaultdict

from .relations import kind


class Catalog:
    """Resolve public identities without collapsing same-named scoped entities."""

    def __init__(self, records, owner_candidates=None):
        self.records = records
        self.owner_candidates = owner_candidates
        self.local = defaultdict(list)
        self.full = defaultdict(list)
        for row in records:
            profile = row.get('profile')
            row['id'] = profile.id if profile is not None and not profile.legacy else (
                row.get('id') or (row.get('meta') or {}).get('id') or row['path'].stem
            )
            row['identity_status'] = 'UNVERIFIED'
            row['identity_evidence'] = '归属链未核实'
            local_id = profile.local_id if profile is not None and not profile.legacy else row['id']
            self.local[local_id].append(row)
        for row in records:
            self._identify(row, set())
        for row in records:
            if row.get('id'):
                self.full[row['id']].append(row)

    def _owner_candidates_for(self, row, target, wanted, active):
        leaf = target.rsplit('/', 1)[-1]
        candidates = list(self.local.get(leaf, []))
        if self.owner_candidates is not None:
            candidates = list(self.owner_candidates(row, target, candidates))
        verified = []
        for candidate in candidates:
            self._identify(candidate, active | {str(row['path'])})
            if candidate.get('identity_status') != 'PASS':
                continue
            if kind(candidate.get('local_id') or candidate.get('id', '')) != wanted:
                continue
            if '/' in target and candidate.get('id') != target:
                continue
            verified.append(candidate)
        return verified

    def _identify(self, row, active):
        if row.get('identity_status') != 'UNVERIFIED' or row.get('identity_evidence') != '归属链未核实':
            return
        key = str(row['path'])
        if key in active or not row.get('valid', True):
            return
        profile = row.get('profile')
        is_v2 = profile is not None and not profile.legacy
        if is_v2:
            row['id'] = profile.id
            row['local_id'] = profile.local_id
        entity_kind = kind((profile.id if is_v2 else row['id']))
        if entity_kind not in ('MS', 'API'):
            row.update(
                id=profile.id if is_v2 else row['id'],
                identity_status='PASS',
                identity_evidence=(
                    'Profile v2 全局身份；唯一性按实际覆盖另查'
                    if is_v2 else '全局身份字面量；唯一性按实际覆盖另查'
                ),
            )
            return
        wanted = 'APP' if entity_kind == 'MS' else 'MS'
        owners = {target for verb, target, _ in row.get('edges', []) if verb == 'implements_to'}
        if len(owners) != 1:
            if is_v2:
                row['identity_evidence'] = f'{entity_kind} 完整身份的归属宿主未核实'
            else:
                row.update(
                    identity_status='FAIL',
                    identity_evidence=f'{entity_kind} 必须恰好归属一个 {wanted}',
                )
            return
        owner = next(iter(owners))
        if not is_v2 and kind(owner) != wanted:
            row.update(
                identity_status='FAIL',
                identity_evidence=f'{entity_kind} 必须归属 {wanted}，实际目标为 {kind(owner)}',
            )
            return
        verified = self._owner_candidates_for(row, owner, wanted, active | {key})
        if len(verified) != 1:
            row['identity_evidence'] = f'归属 {owner} 有 {len(verified)} 个已核实候选，禁止猜选'
            return
        resolved_owner = verified[0]['id']
        computed = f'{resolved_owner}/{profile.local_id if is_v2 else row["id"]}'
        if is_v2 and profile.id != computed:
            row.update(
                identity_status='FAIL',
                identity_evidence=f'id {profile.id} 与已核实归属 {computed} 不一致',
            )
            return
        row.update(
            id=computed,
            local_id=computed.rsplit('/', 1)[-1],
            identity_status='PASS',
            identity_evidence=f'已读取 implements_to 归属: {verified[0]["path"]}',
        )

    def resolve(self, identity):
        candidates = self.full.get(identity, []) if '/' in identity else self.local.get(identity, [])
        if not candidates:
            return None, 'UNVERIFIED', f'{identity}: 声明范围未发现唯一候选'
        if len(candidates) != 1:
            return None, 'AMBIGUOUS', f'{identity}: 候选数量 {len(candidates)}，不能唯一定位'
        row = candidates[0]
        profile = row.get('profile')
        if ('/' not in identity and profile is not None and not profile.legacy
                and kind(profile.hierarchy) in ('MS', 'API')):
            return None, 'UNVERIFIED', 'Profile v2 限定身份只允许 id 查询，裸局部 ID 仅兼容旧格式'
        if row.get('identity_status') != 'PASS':
            return None, row['identity_status'], row['identity_evidence']
        if len(self.full.get(row['id'], [])) != 1:
            return None, 'AMBIGUOUS', '完整身份存在多个 SSOT'
        return row, 'PASS', row['identity_evidence']

    def duplicates(self):
        return {
            identity: rows for identity, rows in self.full.items()
            if len(rows) > 1 and (
                '/' in identity or any(row.get('identity_status') == 'PASS' for row in rows)
            )
        }

    def public(self):
        return [
            {
                'id': row.get('id'),
                'path': str(row['path']),
                'root': str(row['root']),
                'status': row['identity_status'],
                'evidence': row['identity_evidence'],
            }
            for row in self.records
        ]

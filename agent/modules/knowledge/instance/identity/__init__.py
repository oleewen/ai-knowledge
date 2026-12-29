"""Scoped instance identities, UUIDv5 keys, and evidence-based disambiguation.

Identity rules come from the Ontology Model ``identity`` declaration; this
package never reads paths as ownership evidence and never guesses hosts.
"""
from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping

from modules.knowledge.ontology.model.profile import check_runtime_metadata

MODEL_PATH = (
    Path(__file__).resolve().parents[2]
    / "ontology"
    / "model"
    / "schemas"
    / "schema.json"
)
_SEGMENT_RE = re.compile(r"^[A-Z][A-Z0-9]*-[A-Za-z0-9_][A-Za-z0-9_-]*$")
_BSD_SUFFIX = {"-L1": "BSD1", "-L2": "BSD2", "-L3": "BSD3"}
_BSD_LAYER = {"enterprise": "BSD1", "business": "BSD2", "system": "BSD3"}


class IdentityError(ValueError):
    """限定类型缺少宿主，或宿主链无法唯一消歧。"""


@dataclass(frozen=True)
class EntityIdentity:
    """Resolved public identity and its runtime keys."""

    id: str
    local_id: str
    node_key: str
    iri: str
    path: Path
    layer: str
    hierarchy: str
    perspective: str
    status: str
    evidence: str

    @property
    def identity_status(self) -> str:
        return self.status


@lru_cache(maxsize=1)
def _schema() -> dict:
    try:
        data = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取 ontology schema {MODEL_PATH}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("ontology schema 根必须为对象")
    return data


def scoped_hosts() -> dict[str, str]:
    hosts = _schema().get("identity", {}).get("scoped_hosts")
    if not isinstance(hosts, dict) or not hosts:
        raise IdentityError("模型缺少 identity.scoped_hosts")
    return {str(key): str(value) for key, value in hosts.items()}


def host_chain(hierarchy: str, hosts: Mapping[str, str] | None = None) -> tuple[str, ...]:
    table = hosts if hosts is not None else scoped_hosts()
    chain: list[str] = []
    current = hierarchy
    seen = {current}
    while current in table:
        current = str(table[current])
        if current in seen:
            raise IdentityError(f"identity.scoped_hosts 存在环: {hierarchy}")
        seen.add(current)
        chain.append(current)
    return tuple(reversed(chain))


def identity(entity: str, host: str) -> str:
    """Return the scoped identity. MS host is APP; AS/API host chain is APP/MS."""
    if not isinstance(entity, str) or "/" in entity or not _SEGMENT_RE.fullmatch(entity):
        raise IdentityError("entity 必须为局部身份")
    hierarchy = entity.split("-", 1)[0]
    hosts = scoped_hosts()
    if hierarchy not in hosts:
        raise IdentityError(f"{hierarchy} 不是按宿主限定的类型")
    required = host_chain(hierarchy, hosts)
    if not isinstance(host, str) or not host:
        raise IdentityError(f"{hierarchy} 缺少宿主，不能消歧")
    parts = host.split("/")
    if len(parts) != len(required) or any(not part for part in parts):
        raise IdentityError(f"{hierarchy} 需要宿主链 {'/'.join(required)}")
    for part, prefix in zip(parts, required):
        if not _SEGMENT_RE.fullmatch(part) or part.split("-", 1)[0] != prefix:
            raise IdentityError(f"{hierarchy} 宿主段必须为 {prefix}")
    return f"{host}/{entity}"


def _uuid_namespace(namespace: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(namespace))
    except (TypeError, ValueError) as exc:
        raise ValueError("namespace 必须为 UUIDv5 命名空间") from exc


def node_key(id: str, namespace: Any | None = None) -> str:
    space = namespace if namespace is not None else _schema()["namespace"]["uuid5_namespace"]
    return str(uuid.uuid5(_uuid_namespace(space), id))


def entity_iri(id: str, namespace: Any | None = None) -> str:
    template = _schema()["namespace"]["entity_iri_template"]
    return template.format(uuid5=node_key(id, namespace))


def perspective_and_layer(hierarchy: str) -> tuple[str, str]:
    for item in _schema()["classes"]["types"]:
        if item["hierarchy"] == hierarchy:
            if not item.get("abstract"):
                return item["perspective"], item["layer"]
            if item.get("levels"):
                return item["perspective"], item["levels"][0]["layer"]
        if item.get("abstract") and hierarchy.startswith(item["hierarchy"] + "-L"):
            suffix = hierarchy.rsplit("L", 1)[1]
            if suffix.isdigit():
                level = int(suffix)
                match = next((level_item for level_item in item.get("levels", [])
                              if level_item["level"] == level), None)
                if match is None and re.fullmatch(r"BSD-L[1-9][0-9]*", hierarchy):
                    match = item["levels"][-1]
                if match is not None:
                    return item["perspective"], match["layer"]
    raise ValueError(f"非法 hierarchy: {hierarchy}")


def kind(eid: str, scope_by_id: Mapping[str, str] | None = None) -> str:
    """Entity kind. BSD level is taken from ID suffix > layer scope > schema default."""
    value = eid.rsplit("/", 1)[-1]
    prefix = value.split("-", 1)[0]
    if prefix == "BSD":
        for suffix, name in _BSD_SUFFIX.items():
            if value.endswith(suffix):
                return name
        if scope_by_id and value in scope_by_id:
            return _BSD_LAYER.get(scope_by_id[value], "BSD1")
        return "BSD1"
    return prefix


def local_id(full_id: str) -> str:
    return full_id.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class ClauseRef:
    """A governance-side reference within the caller's visible libraries."""

    library: str
    entity: str
    local: str | None = None

    @property
    def host(self) -> ClauseRef:
        return ClauseRef(self.library, self.entity)


class ClauseIndex:
    """Index successive complete host snapshots in memory, without writing back."""

    def __init__(self):
        self._current: dict[ClauseRef, dict[str, str]] = {}
        self._retired: dict[ClauseRef, set[str]] = defaultdict(set)

    def register(self, host: ClauseRef, entries: Iterable[tuple[str, str]]) -> None:
        if not host.library.strip() or host.local is not None:
            raise IdentityError("需要库与宿主完整身份")
        prefix = local_id(host.entity).split("-", 1)[0]
        if prefix in scoped_hosts():
            owner, _, leaf = host.entity.rpartition("/")
            identity(leaf, owner)
        elif not _SEGMENT_RE.fullmatch(host.entity):
            raise IdentityError("非法宿主身份")
        perspective_and_layer(prefix)
        current = {}
        for key, title in entries:
            if not key.strip() or key in current or key in self._retired[host]:
                raise IdentityError(f"{host} 局部标识为空、重复或已退役: {key}")
            current[key] = title
        self._retired[host].update(self._current.get(host, {}).keys() - current.keys())
        self._current[host] = current

    def resolve(self, ref: ClauseRef) -> str:
        try:
            entries = self._current[ref.host]
            return ref.entity if ref.local is None else entries[ref.local]
        except KeyError as exc:
            raise IdentityError(f"引用失效或不在可见范围: {ref}") from exc

    def references(self, ref: ClauseRef, ledger: Mapping[str, Iterable[ClauseRef]]) -> set[str]:
        self.resolve(ref)
        return {record for record, targets in ledger.items()
                if any(target == ref or target.host == ref for target in targets)}


class Catalog:
    """Resolve public identities without collapsing same-named scoped entities."""

    def __init__(self, records: Iterable[dict], owner_candidates=None):
        self.records = list(records)
        self.owner_candidates = owner_candidates
        self.local: dict[str, list[dict]] = defaultdict(list)
        self.full: dict[str, list[dict]] = defaultdict(list)
        for row in self.records:
            profile = row.get("profile")
            # 已判无效的记录由上游报告原始位置和原因，_identify 会跳过它。
            if row.get("valid", True):
                meta = row.get("meta") or {}
                check_runtime_metadata(meta.get("ontology", meta))
                if profile is None and "type" in row:
                    check_runtime_metadata(row)
            row["id"] = profile.id if profile is not None and not profile.legacy else (
                row.get("id") or (row.get("meta") or {}).get("id") or Path(row["path"]).stem
            )
            row["identity_status"] = "UNVERIFIED"
            row["identity_evidence"] = "归属链未核实"
            local = profile.local_id if profile is not None and not profile.legacy else row["id"]
            self.local[local].append(row)
        for row in self.records:
            self._identify(row, set())
        for row in self.records:
            if row.get("id"):
                self.full[row["id"]].append(row)

    def _owner_candidates_for(self, row, target, wanted, active):
        leaf = target.rsplit("/", 1)[-1]
        candidates = list(self.local.get(leaf, []))
        if self.owner_candidates is not None:
            candidates = list(self.owner_candidates(row, target, candidates))
        verified = []
        for candidate in candidates:
            self._identify(candidate, active | {str(row["path"])})
            if candidate.get("identity_status") != "PASS":
                continue
            if kind(candidate.get("local_id") or candidate.get("id", "")) != wanted:
                continue
            if "/" in target and candidate.get("id") != target:
                continue
            verified.append(candidate)
        return verified

    def _identify(self, row, active):
        if row.get("identity_status") != "UNVERIFIED" or row.get("identity_evidence") != "归属链未核实":
            return
        key = str(row["path"])
        if key in active or not row.get("valid", True):
            return
        profile = row.get("profile")
        is_v2 = profile is not None and not profile.legacy
        if is_v2:
            row["id"] = profile.id
            row["local_id"] = profile.local_id
        entity_kind = kind(profile.id if is_v2 else row["id"])
        if entity_kind not in scoped_hosts():
            row.update(
                id=profile.id if is_v2 else row["id"],
                identity_status="PASS",
                identity_evidence=(
                    "Profile v2 全局身份；唯一性按实际覆盖另查"
                    if is_v2 else "全局身份字面量；唯一性按实际覆盖另查"
                ),
            )
            return
        wanted = scoped_hosts()[entity_kind]
        owners = {target for verb, target, _ in row.get("edges", []) if verb == "implements_to"
                  and (wanted != "MS" or kind(target) == wanted)}
        if len(owners) != 1:
            if is_v2:
                row["identity_evidence"] = f"{entity_kind} 完整身份的归属宿主未核实"
            else:
                row.update(
                    identity_status="FAIL",
                    identity_evidence=f"{entity_kind} 必须恰好归属一个 {wanted}",
                )
            return
        owner = next(iter(owners))
        if not is_v2 and kind(owner) != wanted:
            row.update(
                identity_status="FAIL",
                identity_evidence=f"{entity_kind} 必须归属 {wanted}，实际目标为 {kind(owner)}",
            )
            return
        verified = self._owner_candidates_for(row, owner, wanted, active | {key})
        if len(verified) != 1:
            row["identity_evidence"] = f"归属 {owner} 有 {len(verified)} 个已核实候选，禁止猜选"
            return
        resolved_owner = verified[0]["id"]
        computed = f"{resolved_owner}/{profile.local_id if is_v2 else row['id']}"
        if is_v2 and profile.id != computed:
            row.update(
                identity_status="FAIL",
                identity_evidence=f"id {profile.id} 与已核实归属 {computed} 不一致",
            )
            return
        row.update(
            id=computed,
            local_id=computed.rsplit("/", 1)[-1],
            identity_status="PASS",
            identity_evidence=f"已读取 implements_to 归属: {verified[0]['path']}",
        )

    def resolve(self, identity_value: str):
        candidates = self.full.get(identity_value, []) if "/" in identity_value else self.local.get(identity_value, [])
        if not candidates:
            return None, "UNVERIFIED", f"{identity_value}: 声明范围未发现唯一候选"
        if len(candidates) != 1:
            return None, "AMBIGUOUS", f"{identity_value}: 候选数量 {len(candidates)}，不能唯一定位"
        row = candidates[0]
        profile = row.get("profile")
        if ("/" not in identity_value and profile is not None and not profile.legacy
                and profile.hierarchy in scoped_hosts()):
            return None, "UNVERIFIED", "Profile v2 限定身份只允许 id 查询，裸局部 ID 仅兼容旧格式"
        if row.get("identity_status") != "PASS":
            return None, row["identity_status"], row["identity_evidence"]
        if len(self.full.get(row["id"], [])) != 1:
            return None, "AMBIGUOUS", "完整身份存在多个 SSOT"
        return row, "PASS", row["identity_evidence"]

    def duplicates(self):
        return {
            identity_value: rows for identity_value, rows in self.full.items()
            if len(rows) > 1 and (
                "/" in identity_value or any(row.get("identity_status") == "PASS" for row in rows)
            )
        }

    def public(self):
        return [
            {
                "id": row.get("id"),
                "path": str(row["path"]),
                "root": str(row["root"]),
                "status": row["identity_status"],
                "evidence": row["identity_evidence"],
            }
            for row in self.records
        ]


__all__ = [
    "Catalog",
    "ClauseIndex",
    "ClauseRef",
    "EntityIdentity",
    "IdentityError",
    "MODEL_PATH",
    "entity_iri",
    "host_chain",
    "identity",
    "kind",
    "local_id",
    "node_key",
    "perspective_and_layer",
    "scoped_hosts",
]

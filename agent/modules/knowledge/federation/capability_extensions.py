"""v2 DC 责任链与业务扩展。查询范围由调用方显式提供。"""
import json
from pathlib import Path

from modules.knowledge.federation import links, relations
from modules.knowledge.federation._markdown import prose_only
from modules.knowledge.federation.identity_contract import query_identity
from modules.knowledge.instance.document.markdown import iter_bundle_markdown_files
from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.profile import parse_ontology_profile
from modules.knowledge.ontology.query.business_solution import extension_resolve


def _catalog(roots):
    records = {}
    for root in dict.fromkeys(roots):
        if not (root / "knowledge").is_dir():
            raise ValueError(f"来源库不可读 {root}")
        for path in iter_bundle_markdown_files(root / "knowledge"):
            text = path.read_text(encoding="utf-8")
            match = frontmatter.FRONTMATTER_RE.match(text)
            if not match:
                continue
            meta = frontmatter.parse(match[1]).get("ontology", {})
            if not isinstance(meta, dict) or meta.get("model_version") != "v2":
                continue
            if not _text(meta.get("id")):
                raise ValueError(f"缺少实体身份 {path}")
            eid = meta["id"]
            if "extension_points" in meta or "extension_bindings" in meta:
                parse_ontology_profile({"ontology": meta})
            if eid in records:
                raise ValueError(f"{eid} 重复主定义 {records[eid][0]} 和 {path}")
            records[eid] = path, meta, text[match.end():]
    return records


def trace(root, dc):
    """按 parent 追至企业能力，额外支撑独列。"""
    records = _catalog([root, *(p.local_doc_root() for p in links.walk_parents(root))])
    chain = []
    result = {"chain": chain}
    while True:
        if dc in chain or dc not in records:
            raise ValueError(f"{dc} 分解链循环或缺失")
        chain.append(dc)
        _, meta, body = records[dc]
        if meta["hierarchy"] == "EC" and len(chain) > 1:
            return result
        if meta["hierarchy"] != "DC":
            raise ValueError(f"{dc} 非 DC")
        edges, _ = relations.parse(body, prose_only)
        targets = {}
        for verb, target, _ in edges:
            targets.setdefault(verb, set()).add(target)
        owners = targets.get("maps_to", set())
        parents = targets.get("parent", set())
        if len(owners) != 1 or len(parents) != 1:
            raise ValueError(f"{dc} 归属和主链必须唯一")
        owner = owners.pop()
        if owner not in records or records[owner][1]["hierarchy"].split("-")[0] not in ("BD", "BSD"):
            raise ValueError(f"{dc} 缺少领域 {owner}")
        if len(chain) == 1:
            result.update(owner=owner, supports=sorted(targets.get("supports_to", ())))
        dc = parents.pop()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _names(row, field):
    items = row.get(field)
    if not isinstance(items, list) or not all(map(_text, items)):
        raise ValueError(f"EP {field} 需要名称列表")
    return set(items)


def _points(meta):
    raw = meta.get("extension_points", [])
    if not isinstance(raw, list) or meta["hierarchy"] not in ("DC", "BP", "ACT"):
        raise ValueError("EP extension_points 需要 DC、BP 或 ACT 内嵌列表")
    points = {}
    for item in raw:
        point = json.loads(item) if isinstance(item, str) else None
        if not isinstance(point, dict) or not _text(point.get("id")) or point["id"] in points:
            raise ValueError("EP id 缺失或重复")
        if not _text(point.get("identity_contract")) or point.get("selection_mode") not in (
                "exclusive", "composition", "ordered"):
            raise ValueError("EP identity_contract 或 selection_mode 无效")
        if not isinstance(point.get("required"), bool) or not isinstance(point.get("allow_default", False), bool):
            raise ValueError("EP required 或 allow_default 无效")
        if point.get("allow_default") and not _text(point.get("default_behavior")):
            raise ValueError("EP default_behavior 缺失")
        _names(point, "inputs")
        _names(point, "outputs")
        if _names(point, "immutable_constraints") & _names(point, "variable"):
            raise ValueError("EP 不变约束不能声明为可变")
        points[point["id"]] = point
    return points


def _bindings(meta, records):
    raw = meta["extension_bindings"]
    rows = json.loads(raw) if isinstance(raw, str) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("EP extension_bindings 需要 JSON 对象数组")
    for row in rows:
        host = row.get("extension_host")
        key = row.get("extension_point")
        if not _text(host) or host not in records:
            raise ValueError(f"EP extension_host 未找到 {host}")
        points = _points(records[host][1])
        if not _text(key) or key not in points:
            raise ValueError(f"EP extension_point 未找到 {host}#{key}")
        point = points[key]
        if meta["hierarchy"] not in ("BR", "ACT", "BP") or row.get("behavior_ref") != meta["id"]:
            raise ValueError("EP behavior_ref 必须引用声明行为自身")
        condition = row.get("identity_condition")
        if not isinstance(condition, dict) or not condition or not all(
                _text(k) and _text(v) for k, v in condition.items()):
            raise ValueError("EP identity_condition 必须声明身份条件")
        for field in ("inputs", "outputs"):
            if _names(row, field) != set(point[field]):
                raise ValueError(f"EP {field} 与 {host}#{key} 不一致")
        if not _names(row, "changes") <= set(point["variable"]):
            raise ValueError(f"EP changes 突破 {host}#{key} 不变约束")
        if point["selection_mode"] == "ordered" and type(row.get("order")) is not int:
            raise ValueError("EP order 必须为整数")
        if records[host][1]["hierarchy"] in ("BP", "ACT"):
            from modules.knowledge.ontology.model.process_activity import enforce_rules
            enforce_rules(records, host, meta, point)
        yield row


def validate_extensions(path, meta):
    if meta.get("model_version") != "v2":
        return
    if "extension_points" in meta:
        _points(meta)
    if "extension_bindings" in meta:
        root = next((p.parent for p in Path(path).parents if p.name == "knowledge"), None)
        if root is None:
            raise ValueError(f"EP 缺少知识库根目录 {path}")
        list(_bindings(meta, _catalog([root])))


def _scope(root, host, point_id, providers):
    records = _catalog([root, *providers])
    if host not in records or not records[host][0].is_relative_to(root):
        raise ValueError(f"EP extension_host 缺少标准定义 {host}")
    if point_id not in _points(records[host][1]):
        raise ValueError(f"EP extension_point 未找到 {host}#{point_id}")
    point = _points(records[host][1])[point_id]
    point["unique"] = point["selection_mode"] == "exclusive"
    rows = [dict(row, id=meta["id"], declared_by=str(path), conflict_group=point_id)
            for path, meta, _ in records.values() if "extension_bindings" in meta
            for row in _bindings(meta, records)
            if row["extension_host"] == host and row["extension_point"] == point_id]
    return point, rows


def declarations(root, host, point_id, *, providers=()):
    """从稳定点位反查所有声明文件，不按当次身份过滤。"""
    _, rows = _scope(root, host, point_id, providers)
    return {row["id"]: row["declared_by"] for row in rows}


def resolve(root, host, point_id, *, values, sources, providers=()):
    """按标准方的有效 BI 契约选择仓库策略。"""
    point, rows = _scope(root, host, point_id, providers)
    identity = query_identity(root, point["identity_contract"], values=values, sources=sources)
    if identity["status"] != "PASS":
        return identity
    missing = set()
    for row in rows:
        condition = row["identity_condition"]
        unknown = condition.keys() - identity["dimensions"].keys()
        if unknown:
            raise ValueError(f"EP identity_condition 未声明维度 {sorted(unknown)}")
        if all(values[key] == condition[key] for key in condition.keys() & values.keys()):
            missing.update(condition.keys() - values.keys())
    if missing:
        return {"status": "UNVERIFIED", "missing": sorted(missing), "default_policy_used": False}
    if point["required"]:
        point.pop("default_behavior", None)
    return extension_resolve(point, rows, values)

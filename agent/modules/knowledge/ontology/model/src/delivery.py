"""完整快照内校验归属，只从可见证据派生关系。"""
from collections import Counter, defaultdict


def _scope(rows, key):
    scope = {}
    while key:
        row = rows[key]
        scope[row["type"]] = key
        key = row.get("host")
    return scope


def _implementation(key, rows, scopes):
    row = rows[key]
    links = row.get("relations", {})
    attrs = row.get("attributes", {})
    kind = row["type"]
    linked = "SYS" in scopes[key]
    if kind == "MS" and linked and bool(links.get("context")) == bool(attrs.get("exemption")):
        raise ValueError(f"{key} 业务上下文和技术豁免依据须选其一")
    if not linked and kind == "AC":
        raise ValueError(f"{key} 未建联不能定义 AC")
    if kind == "AS" and linked and not links.get("implements_to"):
        raise ValueError(f"{key} 缺少实现的 AC")
    if kind != "API":
        return
    services = links.get("implements_to", [])
    capabilities = {ac for service in services
                    for ac in rows[service].get("relations", {}).get("implements_to", [])}
    business = rows[row["host"]].get("relations", {}).get("context")
    if business and not links.get("maps_to"):
        raise ValueError(f"{key} 缺少业务 UC")
    for case in links.get("maps_to", []):
        if not capabilities.intersection(rows[case].get("relations", {}).get("uses", [])):
            raise ValueError(f"{key} 与 {case} 没有显式实现链")


def _domains(index):
    domains = {}
    for key, item in index.items():
        if item["type"] == "DD":
            for verb, obj in item["edges"]:
                if verb == "objects":
                    if obj in domains:
                        raise ValueError(f"{obj} 主 DD 重复")
                    domains[obj] = key
    return domains


def _validate_domains(rows, index, scopes):
    domains = _domains(index)
    for key, row in rows.items():
        links = row.get("relations", {})
        if row["type"] == "AGG":
            domain = domains.get(links["object"][0])
            if not domain or scopes[domain]["SYS"] != scopes[key]["SYS"]:
                raise ValueError(f"{key} 数字化 BO 缺少本系统主 DD")
        if row["type"] == "ENT" and links.get("domain"):
            aggregate = rows[links["aggregate"][0]]
            default = domains.get(aggregate["relations"]["object"][0])
            if links["domain"][0] != default and not row.get("attributes", {}).get("exception"):
                raise ValueError(f"{key} 主 DD 例外缺少依据")
        if row["type"] == "EVT" and set(links.get("direct", [])) & set(links.get("partial", [])):
            raise ValueError(f"{key} 事件对应冲突")


def _boundaries(key, edges, scopes):
    source = scopes[key]
    for verb, target in edges:
        destination = scopes[target]
        shared_call = verb == "calls" and "SYS" in source and source["SYS"] == destination.get("SYS")
        for level in ("BS", "SYS", "APP"):
            if level == "APP" and ("APP" not in source or shared_call):
                continue
            if level in destination and destination[level] != source.get(level):
                raise ValueError(f"{key} {verb} 跨库引用 {target}")


def _structure(key, row, shards):
    attrs = row.get("attributes", {})
    links = row.get("relations", {})
    if bool(links.get("carries")) == bool(attrs.get("reason")):
        raise ValueError(f"{key} 须声明承载实体或无映射理由")
    for shard in attrs.get("shards", []):
        identity = (tuple(links.get("store_ref", [])), row["host"], shard)
        if identity in shards:
            raise ValueError(f"{key} 分片须归并")
        shards.add(identity)


def validate_delivery(rows, index):
    scopes = {key: _scope(rows, key) for key in rows}
    _validate_domains(rows, index, scopes)
    contexts = defaultdict(set)
    for row in rows.values():
        if row["type"] == "MS":
            contexts[row["host"]].update(row.get("relations", {}).get("context", []))
    products = Counter(row["host"] for row in rows.values() if row["type"] == "PD")
    libraries = set()
    shards = set()
    for key, row in rows.items():
        kind = row["type"]
        attrs = row.get("attributes", {})
        if index[key]["layer"] == "application" and "SYS" not in scopes[key] and not attrs.get("evidence"):
            raise ValueError(f"{key} 未建联实现缺少证据")
        if kind == "DS":
            _structure(key, row, shards)
        if "library" in attrs:
            if attrs["library"] in libraries:
                raise ValueError(f"{key} 逻辑库重复")
            libraries.add(attrs["library"])
        if kind == "SYS" and products[key] != 1:
            raise ValueError(f"{key} 必须对应唯一 PD")
        if kind == "APP" and key not in contexts:
            raise ValueError(f"{key} 缺少逻辑服务")
        if kind in ("MS", "AS", "API", "AC"):
            _implementation(key, rows, scopes)
        if kind in ("DE", "VO", "DMS"):
            referenced = {scopes[target]["BC"] for _, target in index[key]["edges"] if "BC" in scopes[target]}
            if len(referenced) != 1 or not referenced <= contexts[row["host"]]:
                raise ValueError(f"{key} 领域实现跨上下文")
        if kind == "UC":
            index[key]["authorized_roles"] = []
        if index[key]["layer"] in ("system", "application"):
            _boundaries(key, index[key]["edges"], scopes)


def derive_delivery(visible, definitions):
    domains = _domains(visible)
    carriers = set()
    for item in visible.values():
        if item["type"] == "DS":
            store = dict(item["edges"]).get("store_ref")
            if store:
                carriers.update((store, ent) for verb, ent in item["edges"] if verb == "carries")
    for store, ent in sorted(carriers):
        visible[store]["edges"].append(("carries", ent))

    for row in definitions:
        key = row["local_id"]
        if key not in visible:
            continue
        if row["type"] == "ENT" and not row.get("relations", {}).get("domain"):
            links = dict(visible[key]["edges"])
            aggregate = visible.get(links.get("aggregate"), {})
            obj = dict(aggregate.get("edges", [])).get("object")
            if obj in domains:
                visible[key]["edges"].append(("domain", domains[obj]))
        if row["type"] == "SYS":
            for grant in row.get("attributes", {}).get("permissions", []):
                case, role = grant["case"], grant["role"]
                if case in visible and role in visible:
                    visible[case]["authorized_roles"].append(role)

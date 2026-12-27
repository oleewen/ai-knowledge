"""从企业分类主题和可见业务主定义派生产品全景。"""
from pathlib import Path

from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.edge_rules import solution_record
from modules.knowledge.ontology.model.solution import assignments, domain_summary

from .markdown_text import markdown_anchors


def _plan_verified(world, row):
    name, _, anchor = (row["profile"].plan_ref or "").partition("#")
    path = Path(name)
    if path.is_absolute() or path.suffix != ".md" or any(p.startswith(".") for p in path.parts):
        return False
    target = row["root"] / path
    try:
        if target.resolve() != target or target == row["path"]:
            return False
        text = world.snapshot.observe_optional(target)
        return bool(text and text.strip() and (not anchor or anchor in markdown_anchors(text)))
    except (OSError, UnicodeError, ValueError, RuntimeError):
        return False


def _dimensions(world, path, enterprise):
    if path.resolve() != path:
        raise ValueError("分类章节不可经软链读取")
    text = world.snapshot.observe_optional(path)
    match = frontmatter.FRONTMATTER_RE.match(text or "")
    if not match and text and "product_dimensions:" in text.split("# ", 1)[0]:
        raise ValueError("分类章节元数据未闭合")
    rules = frontmatter.parse(match[1]).get("product_dimensions", {}) if match else {}
    if not isinstance(rules, dict):
        raise ValueError("product_dimensions 需要维度映射")
    for key, rule in rules.items():
        if key in ("domain", "dc_domain", "bs") or not isinstance(rule, list) or len(rule) < 3:
            raise ValueError(f"{key} 需要独立维度、选择模式、适用条件与取值")
        mode, scope, *values = rule
        if mode not in ("single", "multi") or not all(
                isinstance(v, str) and v.strip() and "=" not in v for v in values
        ) or len(values) != len(set(values)):
            raise ValueError(f"{key} 选择模式或分类值无效")
        if scope != "*" and (not isinstance(scope, str) or not scope.startswith("BS-")
                             or not any(r["root"] == enterprise and r["id"] == scope
                                        and r["valid"] for r in world.records)):
            raise ValueError(f"{key} 适用 BS 无效 {scope}")
    return rules


def _targets(row, verb, prefixes):
    return {target for edge, target, _ in row["edges"]
            if edge == verb and target.startswith(prefixes)}


def _domains(world, row, owner_domains):
    prefixes = ("BD-", "BSD-")
    capabilities = _targets(row, "supports_to", "DC-")
    capabilities.update(ref for ref in row["profile"].capability_refs if ref.startswith("DC-"))
    dc_domains = set()
    for ref in capabilities:
        dc, status, _ = world.target(row, ref)
        if status != "PASS":
            continue
        targets = _targets(dc, "maps_to", prefixes)
        if len(targets) == 1:
            domain = targets.pop()
            if world.target(dc, domain)[1] == "PASS":
                dc_domains.add(domain)
    return {"domain": sorted(owner_domains), "dc_domain": sorted(dc_domains)}


def _selections(refs, rules, owner):
    selected = {}
    for ref in refs:
        key, _, value = ref.partition("=")
        if key not in rules:
            raise ValueError(f"{key} 未定义或为派生维度")
        mode, scope, *values = rules[key]
        if scope not in ("*", owner):
            raise ValueError(f"{key} 不适用于 {owner}")
        if value not in values:
            raise ValueError(f"{key} 无效分类值 {value}")
        choices = selected.setdefault(key, [])
        if value in choices or (choices and mode == "single"):
            raise ValueError(f"{key} 重复或违反单选约束")
        choices.append(value)
    for key, rule in rules.items():
        if rule[1] in ("*", owner) and key not in selected:
            raise ValueError(f"{key} 适用但缺少选择")
    return selected


def check(report, world, selected_paths):
    layer = report.context["layer"]
    if layer not in ("enterprise", "business"):
        return
    product = world.root / "knowledge/product"
    if report.context["selection"]["partial"] and not any(
            product in path.parents for path in selected_paths):
        return
    enterprise = world.root if layer == "enterprise" else world.parents.get(world.root)
    rules = {}
    if enterprise in world.readable:
        path = enterprise / "knowledge/product/chapters/product-classification.md"
        try:
            rules = _dimensions(world, path, enterprise)
        except (OSError, ValueError, RuntimeError) as error:
            report.add("structure", "FAIL", path, "product.dimensions", str(error))
            return
    view = report.context["product_landscape"] = {
        "by_bs": {}, "by_dimension": {}, "planned": {},
        "uncovered": [c["root"] for c in world.coverage
                      if c["layer"] == "business" and c["status"] != "PASS"],
    }
    records = {item["id"]: solution_record(item) for item in world.records
               if item["root"] == enterprise and item["id"].startswith(("EC-", "BD-", "BSD-"))
               and world.target(item, item["id"])[1] == "PASS"}
    for row in world.records:
        if row["layer"] != "business" or not row["id"].startswith("PL-"):
            continue
        if row["root"] not in world.consumer_roots or (layer == "business" and not row["selected"]):
            continue
        if not row["valid"] or not row["profile"]:
            report.add("structure", "FAIL", row["path"], "product.line", "PL 主定义无效")
            continue
        if row["profile"].product_classes and enterprise not in world.readable:
            report.add("relations", "UNVERIFIED", row["path"], "product.dimensions", "企业分类不可读")
            continue
        owners = [target for verb, target, _ in row["edges"] if verb == "parent"]
        if len(owners) != 1 or not owners[0].startswith("BS-"):
            report.add("relations", "FAIL", row["path"], "product.owner", "PL 必须唯一归属 BS")
            continue
        owner = owners[0]
        bs, status, detail = world.target(row, owner)
        if status != "PASS":
            report.add("relations", status, row["path"], "product.owner", detail)
            continue
        line = row["id"]
        if world.catalog.resolve(line)[1] != "PASS":
            # 统一身份校验已报告重复主定义，不能从中任选一个。
            continue
        try:
            owner_domains = domain_summary(assignments(bs["meta"]), records)["assumed"]
            selected = _selections(row["profile"].product_classes, rules, owner)
        except ValueError as error:
            report.add("relations", "FAIL", row["path"], "product.classification", str(error))
            continue
        if row["profile"].planning_status == "planned":
            if not _plan_verified(world, row):
                report.add("references", "UNVERIFIED", row["path"], "product.plan",
                           "规划 PL 缺少可核实的本库 plan_ref")
                continue
            view["planned"][line] = row["profile"].plan_ref
        view["by_bs"].setdefault(owner, []).append(line)
        groups = view["by_dimension"]
        selected.update(_domains(world, row, owner_domains))
        for key, values in selected.items():
            for value in values:
                groups.setdefault(key, {}).setdefault(value, []).append(line)

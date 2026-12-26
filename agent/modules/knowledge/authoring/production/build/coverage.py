"""Read-only appraisal of review declarations against the main branch."""
import json

from . import impact
from .application import snapshot

QUESTIONS = [f"{view}{i:02}" for view, count in zip("BPADT", (5, 5, 7, 5, 6))
             for i in range(1, count + 1)]
STATES = ("已覆盖", "部分覆盖", "待建设", "待核实", "有据不适用")


def present(row, *keys):
    return all(isinstance(row.get(k), str) and row[k].strip() for k in keys)


def assess(answer, objects, verified):
    status = answer.get("status", "待核实")
    if status not in STATES:
        raise ValueError("未知评价状态")
    entity = answer.get("entity")
    item = objects.get(entity, {})
    result = dict(answer, status=status, locations=item.get("locations", []))
    if status == "待建设":
        return result
    if not present(answer, "scope", "version", "evidence"):
        reason = "缺范围、版本或依据"
    elif (entity, answer["version"]) not in verified:
        reason = "实体或版本待复核"
    elif status == "有据不适用" and not present(answer, "reason"):
        reason = "缺不适用理由"
    elif status == "部分覆盖" and not present(answer, "gap"):
        reason = "缺未覆盖范围"
    elif status == "已覆盖" and present(answer, "gap"):
        return dict(result, status="部分覆盖")
    else:
        return result
    return dict(result, status="待核实", pending=reason)


SOURCES = {"入口": "路由与订阅清单", "核心操作": "操作目录", "条款": "生效 AC",
           "读写": "读写清单", "技术依赖": "配置绑定", "源码": "仓库范围",
           "上层映射": "父库分配表", "时效": "待复核对象清单"}


def mapping(value):
    if not isinstance(value, dict):
        raise ValueError("评价项须为对象")
    return value


def dimension(name, row, verified):
    total = row.get("total")
    if total is not None and (type(total) is not int or total < 0 or not present(row, "source")):
        raise ValueError(f"{name} 需非负整数分母和清单来源")
    blind = list(impact.strings(row, "blind"))
    if total is None:
        blind.append("未提供完整分母")
    seen = set()
    count = 0
    entries = row.get("verified", [])
    if not isinstance(entries, list):
        raise ValueError("需逐项列出核实依据")
    for entry in entries:
        if not present(mapping(entry), "id", "entity", "version") or entry["id"] in seen:
            raise ValueError(f"{name} 清单项重复或缺少定位")
        seen.add(entry["id"])
        if (entry["entity"], entry["version"]) in verified:
            count += 1
        else:
            blind.append(entry["id"] + "待复核")
    if total is not None and len(seen) > total:
        raise ValueError(f"{name} 清单超出分母")
    if total is not None and len(seen) < total and not row.get("blind"):
        blind.append("未列明其余清单项")
    result = dict(total=total, source=row["source"] if present(row, "source") else SOURCES[name],
                  verified=count, blind=blind)
    if total:
        result["percent"] = round(count / total * 100, 2)
    return result


def evaluate(root, app, review_path):
    report = impact.preview(root, app, review_path, mode="readonly")
    raw, stamp = snapshot(review_path)
    if stamp != report["review_snapshot"]:
        raise ValueError("复核材料已变更")
    review = json.loads(raw)
    objects = {o["entity"]: o for o in report["objects"]}
    verified = {(c["record"]["entity"], c["record"]["commit"]) for c in report["checks"]
                if c["status"] == "已核实" and objects[c["record"]["entity"]]["impact"] == "无影响"}
    answers = mapping(review.get("questions", {}))
    if answers.keys() - set(QUESTIONS):
        raise ValueError("未知问题编号")
    questions = {k: assess(mapping(answers.get(k, {})), objects, verified) for k in QUESTIONS}
    inventories = mapping(review.get("dimensions", {}))
    if inventories.keys() - SOURCES.keys():
        raise ValueError("未知评价维度")
    dimensions = {k: dimension(k, mapping(inventories.get(k, {})), verified) for k in SOURCES}
    states = {q["status"] for q in questions.values()}
    complete = states <= {"已覆盖", "有据不适用"}
    partial = bool(states & {"已覆盖", "部分覆盖"})
    all_checked = (verified and len({e for e, _ in verified}) == len(objects)
                   and not any(report[k] for k in ("unreviewed", "unmapped", "external_reviews")))
    results = {
        "本地结构": "冲突" if report["blocked"] else "通过",
        "跨库关系": "待核实",
        "语义完整性": "已覆盖" if complete else "部分覆盖" if partial else "待核实",
        "事实核实": "已核实" if all_checked else "部分核实" if verified else "待核实",
    }
    return dict(preview=report, blocked=report["blocked"], questions=questions,
                dimensions=dimensions, results=results,
                limits=["本地结构仅检查维护上下文与复核记录", "未执行跨库校验",
                        "语义来自人工声明", "事实仅核对登记源码范围的主干时效"])

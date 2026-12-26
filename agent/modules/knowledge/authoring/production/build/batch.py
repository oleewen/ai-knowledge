"""Archive selected complete entities. Plan is a JSON list of entity, content,
verified_at, evidence and scan_scope (HARD, SEMANTIC, POSSIBLE lists).
Supply outstanding conflicts as level/reason pairs and unreadable_scope as paths. Only --apply with the batch preview token authorizes it.
"""
from datetime import datetime
import json
from pathlib import Path

from modules.knowledge.indexing import navigation
from modules.knowledge.instance import document
from ...authoring import governance
from .. import archive
from . import freshness, impact, navigation_contribution
from .application import digest, registration, require_text, snapshot


def read(root, path):
    try:
        return document.snapshot(root, str(path.relative_to(root)))
    except FileNotFoundError:
        return None, b""


def write(root, path, before, content):
    state, raw = before
    relative = str(path.relative_to(root))
    if read(root, path) != before:
        raise ValueError(f"目标发生变化 {path}")
    if raw == content.encode():
        return True
    if state is None:
        document.create(root, relative, content.encode())
    else:
        change = document.preview_body(raw.decode(), 0, len(raw), content)
        document.apply_preview(root, relative, change, state)
    return True


def chapter_index(bundle, context, selected, original):
    app = context["app"]
    # A later batch may use a separate review file. Inventory the archive itself.
    directory = bundle / "chapters"
    ids = set(selected)
    for path in directory.rglob("*.md"):
        entity = path.relative_to(directory).with_suffix("").as_posix()
        freshness.validate_entity(entity, context)
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"非法归档路径 {path}")
        ids.add(entity)
    rows = [dict(id=e, title=e.split("/")[-1], path=f"chapters/{e}.md") for e in sorted(ids)]
    contribution = navigation_contribution(rows, coverage="已归档")
    # This local archive has no five-view README tree. Include only the table.
    rendered = navigation.render_knowledge_index(bundle, entities=contribution["entities"])
    table = "\n".join(line for line in rendered.splitlines() if line.startswith("|"))
    if not table:
        raise ValueError("未生成归档索引")
    block = f"{navigation.ENTITY_BEGIN}\n{table}\n{navigation.ENTITY_END}\n"
    return navigation.patch_index_guide(original, block) if original else (
        f"# {app} 归档\n\n## 三、知识视角\n\n### 3.2 实体导航\n\n" + block)


def archive_batch(root, app, review, plan, apply=None):
    registry = registration(root, app)
    context = snapshot(registry)[1]
    review = review.absolute()
    if review.suffix != ".json" or review == registry or review == plan.absolute():
        raise ValueError("需要独立的本地复核 JSON")
    baseline, raw = read(root, review)
    data = json.loads(raw)
    payload, source = snapshot(plan)
    entries = json.loads(payload)
    if not isinstance(entries, list) or not entries:
        raise ValueError("需要非空归档批次")
    selected = {}
    scopes = {level: [] for level in governance.LEVELS}
    conflicts = []
    unreadable = []
    for entry in entries:
        require_text(entry, "entity", "verified_at", "evidence", "content")
        entity = entry["entity"]
        if entity in selected:
            raise ValueError("重复或非法实体")
        if not datetime.fromisoformat(entry["verified_at"].replace("Z", "+00:00")).tzinfo:
            raise ValueError("核实时间需带时区")
        for level in scopes:
            ranges = impact.strings(entry["scan_scope"], level)
            if not ranges:
                raise ValueError(f"缺少 {level} 扫描范围")
            scopes[level].extend(ranges)
        unreadable.extend(impact.strings(entry, "unreadable_scope"))
        for issue in entry.get("conflicts", []):
            require_text(issue, "level", "reason")
            if issue["level"] not in scopes:
                raise ValueError("未知冲突级别")
            conflicts.append(governance.Conflict(issue["level"], "OPEN", entity, issue["reason"]))
        selected[entity] = entry

    report = impact.preview(root, app, review, mode="targeted", targets=selected)
    if report["blocked"] or read(root, review)[0] != baseline:
        raise ValueError("存在冲突或复核记录已变化")
    objects = {item["entity"]: item for item in report["objects"]}
    bundle = Path(".application-knowledge") / app
    guide = root / bundle / "INDEX-GUIDE.md"
    targets = {guide: read(root, guide)}
    chapters = {}
    for entity in selected:
        item = objects[entity]
        if item["action"] in ("缺证", "退役候选"):
            raise ValueError(f"不可归档 {entity}")
        path = root / bundle / "chapters" / (entity + ".md")
        targets[path] = read(root, path)
        chapters[entity] = path

    sources = {freshness.key(s): s for s in report["sources"]}
    for row, check in zip(data["records"], report["checks"]):
        entity = row["entity"]
        if entity not in selected:
            continue
        entry = selected[entity]
        moved = {}
        if check["changed"] and "locations" not in row:
            moved, _ = impact.changes(sources[freshness.key(row)], row["commit"])
        locations = sorted(impact.resolve_locations(row, moved))
        update = dict(commit=check["target"], verified_at=entry["verified_at"],
                      evidence=entry["evidence"], invalidation_scope=locations)
        if any(row[k] != value for k, value in update.items()):
            row.setdefault("history", []).append({k: row[k] for k in update})
        row.update(update, archived=True)
        row.pop("new", None)
        row.pop("locations", None)

    original = targets[guide][1].decode()
    index = chapter_index(root / bundle, report["context"], selected, original)
    result = dict(registration=context, index_digest=digest(index.encode()), plan_path=str(plan.absolute()),
                  impact=report["token"], plan=source, review=str(review),
                  snapshots={str(p): v[0] for p, v in targets.items()}, entities=list(selected))
    result["token"] = digest(json.dumps(result, sort_keys=True).encode())
    gate = governance.evaluate_gate(
        conflicts=conflicts, scan_scope=scopes, unreadable_scope=unreadable,
        sources=[(str(registry), context["sha256"]), (str(plan), source["sha256"]), (str(review), baseline.digest),
                 *[(s["root"], s["commit"]) for s in report["sources"]]],
        targets=[(str(p), state.digest if state else "absent") for p, (state, _) in targets.items()],
        authorization=apply or "")
    if conflicts or unreadable:
        return dict(blocked=True, writes=False, conflict_check=gate.to_dict())
    if apply is None:
        return dict(result, writes=False, objects=report["objects"])
    if apply != result["token"]:
        raise ValueError("授权摘要失配")
    for entity, path in chapters.items():
        if (objects[entity]["impact"] == "仅验证"
                and targets[path][1] != selected[entity]["content"].encode()):
            raise ValueError(f"仅验证不可改写正文 {entity}")
    governance.require_write(gate)
    result["conflict_check"] = gate.to_dict()
    updated = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if (raw == updated.encode() and original == index and
            all(targets[p][1] == selected[e]["content"].encode() for e, p in chapters.items())):
        return dict(result, writes=False)

    def check_sources():
        current = impact.preview(root, app, review, mode="targeted", targets=selected)
        if (current["token"] != report["token"] or snapshot(registry)[1] != context
                or snapshot(plan)[1] != source):
            raise ValueError("归档来源已变化，请重新预览")

    check_sources()
    for entity, path in chapters.items():
        archive.archive_chapter(
            overview_key=entity, chapter=str(path.relative_to(root)), chapter_anchor=entity,
            content=selected[entity]["content"], authorized=bool(apply), governance_pass=governance.can_write(gate),
            write_chapter=lambda chapter, text: write(root, root / chapter, targets[root / chapter], text))
    write(root, guide, targets[guide], index)
    check_sources()
    for entity, path in chapters.items():
        if read(root, path)[1] != selected[entity]["content"].encode():
            raise ValueError("章节已变化，不推进基线")
    if read(root, guide)[1] != index.encode():
        raise ValueError("索引已变化，不推进基线")
    write(root, review, (baseline, raw), updated)
    return dict(result, writes=True)

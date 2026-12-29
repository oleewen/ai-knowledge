"""Read-only adapter for a closed v2 migration batch. No runtime aliases."""
import json
import re
from pathlib import Path

from modules.core.foundation.common.filesystem import transaction as tx
from modules.knowledge.distribution.navigation import validate_links
from modules.knowledge.authoring.production.build import chapters, sources
from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.profile import parse_ontology_profile
from modules.knowledge.ontology.model.src import definitions


def snapshot(root):
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("迁移目录不可用")
    files = {}
    for path in root.rglob("*"):
        name = path.relative_to(root)
        if ".git" in name.parts:
            continue
        if path.is_symlink():
            raise ValueError(f"禁止跟随链接 {name}")
        if path.is_file():
            files[name.as_posix()] = path.read_bytes()
    return files


def samples(files, template):
    result = {}
    for name, raw in files.items():
        if not name.endswith(".md"):
            continue
        keys = {Path(name).stem.encode()}
        keys.update(re.findall(rb'(?m)^\s*(?:- ID|id):\s*"?([A-Z0-9]+-[\w-]+)', raw))
        used = any(key in data for other, data in files.items() if other != name for key in keys)
        if name not in template or used:
            result[name] = "保留"
        elif raw != template[name]:
            result[name] = "迁移"
        else:
            result[name] = "清理候选"
    return result


def solution(profile, body, allocations, parent):
    attrs = dict(owner=profile.responsibility_org, goal=profile.description,
                 boundary=profile.service_scope, enterprise_parent=parent,
                 allocations=[])
    extra = dict(attributes=attrs)
    if profile.applies_to_bu:
        extra["relations"] = dict(participants=profile.applies_to_bu)
    notes = [profile.effective_standard]
    roles = {"主责": "primary", "协同": "collaborator"}
    for item in json.loads(profile.ec_assignments, object_pairs_hook=sources.unique):
        if set(item) != {"ec", "role", "organization", "scope", "service_users", "requirement"}:
            raise ValueError("分配字段待核实")
        allocations.append(dict(bs=profile.id, owner=attrs["owner"], **item))
        if item["role"] == "使用":
            notes.append("旧使用记录（未指定消费） " + " · ".join(item[k] for k in
                         ("ec", "organization", "scope", "service_users", "requirement")))
        else:
            attrs["allocations"].append(dict(capability=item["ec"], role=roles[item["role"]],
                organization=attrs["owner"], team=item["organization"], scope=item["scope"],
                customer=item["service_users"], requirements=item["requirement"]))
    return (f"## {profile.title}\n- 类型: BS\n- ID: {profile.id}\n"
            + "```yaml knowledge\n" + json.dumps(extra, ensure_ascii=False) + "\n```\n"
            + "\n".join(notes) + "\n" + body.partition("## 详细说明\n")[2])


def convert(name, text, allocations, parent):
    match = frontmatter.FRONTMATTER_RE.match(text)
    meta = frontmatter.parse(match[1]) if match else {}
    if "ontology" in meta:
        allowed = {"id", "type", "title", "description", "tags", "timestamp", "hierarchy",
                   "version", "model_version", "responsibility_org", "service_scope",
                   "effective_standard", "ec_assignments", "applies_to_bu"}
        if meta.keys() != {"ontology"} or meta["ontology"].keys() - allowed:
            raise ValueError(f"{name} 未映射字段，须补章")
        if not parent:
            raise ValueError("须核实企业父库 enterprise_parent")
        profile = parse_ontology_profile(text)
        if profile.model_version != "v2" or profile.hierarchy != "BS":
            raise ValueError(f"{name} 须先补章并核实来源版本")
        body = text[match.end():]
        expected = (f"<!-- markdownlint-disable-next-line MD025 -->\n# {profile.title}\n\n"
                    "## 关系\n\n- (none)\n\n## 跨视角\n\n- (none)\n\n## 详细说明\n")
        if not body.startswith(expected):
            raise ValueError(f"{name} 关系与正文待核实")
        return solution(profile, body, allocations, parent)
    return text


def migrate_chapters(draft, review):
    """Resolve old links against the entire batch before editing any declaration."""
    entries = {}
    for name, text in draft.items():
        raw = text.encode()
        parsed = sources.parse_markdown(raw)
        for section in parsed["sections"]:
            if section["level"] != 2:
                continue
            start, end = section["start_byte"], section["end_byte"]
            block = raw[start:end]
            for row, detail in sources.sections(name, block):
                if detail["bindings"]:
                    raise ValueError(f"{name} 须先核实绑定来源")
                entries[name, start, end] = row
    moves = review.get("moves", {})
    ids = [r["local_id"] for r in entries.values()]
    if (any(ids.count(old) != 1 or new in ids for old, new in moves.items())
            or len(set(moves.values())) != len(moves)):
        raise ValueError("身份迁移歧义或复用")

    by_id = {r["local_id"]: r for r in entries.values() if r["type"] in ("BSD", "BD", "BS", "AC", "SYS", "APP")}

    def domain(key):
        seen = set()
        while key in by_id and by_id[key]["type"] == "BSD":
            row = by_id[key]
            if key in seen or by_id.get(row.get("host"), {}).get("type") != "BS":
                raise ValueError(f"{key} 须确认 BS 与 BD")
            seen.add(key)
            links = row.get("relations", {})
            key, = links.get("domain", []) + links.get("parent", [])
        if by_id.get(key, {}).get("type") != "BD":
            raise ValueError(f"{key} 未核实 BD")
        return key

    for (name, start, end), row in reversed(entries.items()):
        kind = row["type"]
        links = row.get("relations", {})
        changes = {}
        if kind == "BSD":
            domain(row["local_id"])
        if kind == "EC":
            for old in links.get("domain", []):
                changes[f"- 关系 domain: {old}"] = f"- 关系 domain: {domain(old)}"
        if kind == "UC":
            for ab in links.get("behaviors", []):
                if not any(ab in by_id.get(ac, {}).get("relations", {}).get("behaviors", [])
                           for ac in links.get("uses", [])):
                    raise ValueError(f"{ab} 缺少 UC → AC → AB 替代路径")
                changes[f"- 关系 behaviors: {ab}"] = ""
        host_kind = by_id.get(row.get("host"), {}).get("type")
        if kind == "DS" and host_kind == "SYS":
            changes["- 类型: DS"] = "- 类型: DB"
        elif kind in ("PDS", "TBL"):
            subtype = "\n- 属性 subtype: TBL" if kind == "TBL" else ""
            changes[f"- 类型: {kind}"] = "- 类型: DS" + subtype
        raw = draft[name].encode()
        if moves:
            relocate(raw[start:end], moves, changes)
        if changes:
            block = edit(raw[start:end], changes, structured=True)
            draft[name] = (raw[:start] + block + raw[end:]).decode()

    for name, replacements in review.get("rewrite", {}).items():
        draft[name] = edit(draft[name].encode(), replacements, structured=False).decode()


def relocate(raw, moves, changes):
    # Only explicit structured lines. Unresolved nested references fail full validation.
    for line in raw.decode().splitlines():
        field, _, value = line.partition(": ")
        if field not in ("- ID", "- 宿主") and not field.startswith("- 关系 "):
            continue
        current = changes.get(line, line)
        if current:
            label, _, target = current.partition(": ")
            moved = "/".join(moves.get(part, part) for part in target.split("/"))
            if moved != target:
                changes[line] = f"{label}: {moved}"


_QUOTES = {"「": "」", "『": "』", "“": "”", "‘": "’", '"': '"', "'": "'"}
_TERM = re.compile(r"(?<![A-Za-z0-9_-])(?:DS|PDS|TBL)(?![A-Za-z0-9_-])")


def narrative_edits(text, positions):
    for old, new in (("DS", "DB"), ("PDS", "DS"), ("TBL", "DS 表子类")):
        yield _TERM.sub(lambda m: new if m.start() in positions and m[0] == old else m[0], text)


def editable_terms(lines):
    """Hold a paragraph until all delimiters are known. Never guess a nested boundary."""
    allowed, pending = {}, {}
    stack, ticks, symmetric = [], None, set()
    ambiguous = False
    for number, line in enumerate(lines):
        if not line.strip():
            if not (ambiguous or stack or ticks):
                allowed.update(pending)
            pending.clear()
            symmetric.clear()
            ambiguous = bool(stack or ticks)
            continue
        positions = set()
        for token in re.finditer(r"`+|.", line):
            char = token[0]
            if char.startswith("`"):
                if not ticks:
                    ticks = char
                elif ticks == char:
                    ticks = None
            elif ticks:
                continue
            elif stack and char == stack[-1]:
                stack.pop()
            elif char in _QUOTES:
                # Straight quotes cannot distinguish another pair from nesting.
                ambiguous |= bool(stack) or char in symmetric
                if char == _QUOTES[char]:
                    symmetric.add(char)
                stack.append(_QUOTES[char])
            elif char in _QUOTES.values():
                ambiguous = True
            elif not stack and char in "DPT":
                positions.add(token.start())
        if stack or ticks:
            ambiguous = True
        if positions:
            pending[number] = positions
    if not ambiguous:
        allowed.update(pending)
    return allowed


def narrative_positions(raw, parsed):
    """Reject whole lines crossing quote/code boundaries, including unclosed spans."""
    masked = bytearray(raw)
    for span in parsed["excluded"]:
        start, end = span["start_byte"], span["end_byte"]
        masked[start:end] = re.sub(rb"[^\r\n]", b" ", raw[start:end])
    allowed = editable_terms(masked.decode().splitlines())
    history = [(s["start_byte"], s["end_byte"]) for s in parsed["sections"]
               if s["heading"].startswith(("历史", "引文", "曾用名"))]
    paragraph = False
    offset = 0
    for number, line in enumerate(masked.splitlines(keepends=True)):
        content = line.decode().strip()
        if not content or content.startswith("#"):
            paragraph = False
        elif content.startswith((">", "历史", "引文", "曾用名")):
            paragraph = True
        if paragraph or any(a <= offset < b for a, b in history):
            allowed.pop(number, None)
        offset += len(line)
    return allowed


def edit(raw, changes, *, structured):
    parsed = sources.parse_markdown(raw)
    regions = parsed["body_regions"]
    allowed = {} if structured else narrative_positions(raw, parsed)
    output, found, offset = [], set(), 0
    for number, line in enumerate(raw.splitlines(keepends=True)):
        text = line.decode().rstrip("\r\n")
        if text in changes and any(a <= offset < b for a, b in regions):
            value = changes[text]
            if text in found or not text.strip():
                raise ValueError("改写位置不唯一")
            if not structured:
                if (number not in allowed or text.lstrip().startswith(("-", "#"))
                        or value == text or value not in narrative_edits(text, allowed[number])):
                    raise ValueError("只可审查改写当前叙事旧称")
            found.add(text)
            line_out = value.encode() + line[len(text.encode()):] if value else b""
            output.append(line_out)
        else:
            output.append(line)
        offset += len(line)
    if found != changes.keys():
        raise ValueError("无法唯一修正声明，请先补章")
    return b"".join(output)


def place_chapters(draft, schema):
    """Keep review keys tied to the source, but render only build-readable destinations."""
    kinds = {kind: (layer, view) for layer, views in schema["types"].items()
             for view, names in views.items() for kind in names}
    layered = any(name.startswith(f"{layer}/knowledge/") for name in draft for layer in schema["types"])
    destinations, placed, occupied = {}, {}, set()
    for name, text in draft.items():
        path = Path(name)
        parts = path.parts
        prefix = parts[0] if layered and parts[0] in schema["types"] else None
        relative = parts[1:] if prefix else parts
        locations = {kinds[row["type"]] for row, _ in sources.sections(name, text.encode())}
        if (len(relative) >= 4 and relative[0] == "knowledge" and relative[2] == "chapters"
                and relative[1] in {view for _, view in kinds.values()} and bool(prefix) == layered):
            target = name
        elif not locations:
            continue  # Non-chapter material stays protected in the source.
        elif len(locations) == 1:
            layer, view = locations.pop()
            root = f"{layer}/" if layered else ""
            target = f"{root}knowledge/{view}/chapters/{path.name}"
        else:
            raise ValueError(f"{name} 须先按层和视角拆章")
        if target.casefold() in occupied:
            raise ValueError(f"章节路径碰撞 {target}")
        occupied.add(target.casefold())
        destinations[name] = target
        placed[target] = text
    for target in placed:
        if any(parent.as_posix() in occupied for parent in Path(target.casefold()).parents):
            raise ValueError(f"章节文件与祖先路径碰撞 {target}")
    return destinations, placed


def preview(*, library, source, version, review_path=None):
    """Rehearse against isolated copies. Review keys use original paths, destinations are build paths."""
    if version != "v2":
        raise ValueError("来源模型版本未知")
    files, template = snapshot(library), snapshot(source)
    for name, raw in files.items():
        if Path(name).name == ".docsconfig" and re.findall(
                rb"(?m)^MODEL_VERSION=(.*)$", raw) != [version.encode()]:
            raise ValueError(f"{name} 来源模型版本不符")
    report = review_path.read_bytes() if review_path else b"{}"
    review = json.loads(report, object_pairs_hook=sources.unique)
    model = (Path(definitions.__file__).parents[1] / "schemas/definitions.json").read_bytes()
    schema = json.loads(model)
    if schema["version"] != "definitions-1":
        raise ValueError("目标版本无映射")
    draft, entries, allocations = {}, [], []
    for name, raw in sorted(files.items()):
        if not name.endswith(".md"):
            continue
        draft[name] = convert(name, raw.decode(), allocations, review.get("enterprise_parent"))
    migrate_chapters(draft, review)
    destinations, placed = place_chapters(draft, schema)
    validate_links({name: tx.File(text.encode()) for name, text in placed.items()}, placed)
    for name, text in placed.items():
        entries.extend(sources.sections(name, text.encode()))
    rows = [row for row, _ in entries]
    graph = definitions.preview(dict(model="definitions-1", validation="full", definitions=rows,
                                     retired=list(review.get("moves", {}))))
    for item in allocations:
        if graph.get(item["ec"], {}).get("type") != "EC":
            raise ValueError(f'{item["ec"]} 能力未解析')
    hashes = [{k: chapters.digest(v) for k, v in group.items()} for group in (files, template)]
    digest = chapters.digest(chapters.encode([hashes, chapters.digest(model), draft, destinations]))
    checked = review.get("checked", {})
    decisions = review.get("decisions", {})
    differences = sorted(k for k in draft.keys() | checked.keys()
                         if k not in draft or draft[k] != checked.get(k) or not all(
                             isinstance(decisions.get(k, {}).get(side), str) and decisions[k][side].strip()
                             for side in ("forward", "reverse")))
    if review.get("verdict") != "pass" or not review.get("reviewer", "").strip():
        differences.append("复核未通过")
    if review.get("digest") != digest:
        differences.append("基线")
    if not rows:
        differences.append("无主定义")
    result = dict(samples=samples(files, template), allocations=allocations, draft=draft,
                  digest=digest, differences=differences, destinations=destinations)
    if not differences:
        entities = {}
        for row, detail in entries:
            host = schema["ownership"]["hosts"].get(row["type"], {})
            key = row["local_id"]
            if host.get("scope") == "host":
                key = row["host"] + "/" + key
            detail.pop("bindings")
            entities[key] = dict(graph[key], declaration=row, evidence=[], **detail)
        origin = dict(model=schema["version"], model_sha256=chapters.digest(model),
                      migration_digest=digest, validation="full")
        rendered = chapters.render(entities, schema, origin)
        result["candidate"] = dict(chapters=placed, graph=graph, index=json.loads(rendered["index.json"]))
    if (files != snapshot(library) or template != snapshot(source)
            or (review_path and report != review_path.read_bytes())):
        raise ValueError("迁移输入外改")
    return result

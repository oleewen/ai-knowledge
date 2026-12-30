"""Candidate chapter build and read-only views share a single model preview."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from modules.core.foundation.common import filesystem
from modules.knowledge.ontology.model.edge_rules import detail_pairs
from modules.knowledge.ontology.model.src import definitions
from . import sources


MODELS = {"definitions-1": "definitions.json", "definitions-2": "definitions-2.json"}
MANUAL_BEGIN = b"<!-- manual:begin -->\n"
MANUAL_END = b"<!-- manual:end -->\n"


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def resolve(root, rev, upstream, repositories, *, version="definitions-1", retired=()):
    entities, model, origin, _ = _snapshot(root, rev, upstream, repositories, version, retired)
    return entities, model, origin


def _snapshot(root, rev, upstream, repositories, version, retired, *, allow_partial=False):
    schema = Path(definitions.__file__).parents[1] / "schemas" / MODELS[version]
    raw = schema.read_bytes()
    model = json.loads(raw)
    if model["version"] != version:
        raise ValueError("模型版本不兼容")
    origin = dict(commit=rev, model=model["version"], model_sha256=digest(raw),
                  validation="full", library=sources.prefix(root), upstream=[])
    entries = list(sources.read(root, rev, preserve=version == "definitions-2"))
    local = {(r["type"], r["local_id"], r.get("host")): (r, d) for r, d in entries}
    rows = [row for row, _ in entries]
    peers, unknown = {}, []
    for spec in upstream:
        path, _, commit = spec.rpartition("@")
        if not path:
            raise ValueError("上游路径为空")
        try:
            commit = sources.pin(path, commit)
            if version == "definitions-2":
                sources.git(path, "cat-file", "-e", f"{commit}:./knowledge")
            pin = dict(library=sources.prefix(path), commit=commit)
            entries_at_pin = list(sources.read(path, commit))
        except (sources.GitReadError, OSError):
            if version != "definitions-2":
                raise
            if not allow_partial:
                raise ValueError(f"UNVERIFIED 外库不可达 {spec}") from None
            unknown.append(dict(library=path, commit=commit, status="UNVERIFIED"))
            continue
        origin["upstream"].append(pin)
        for row, detail in entries_at_pin:
            rows.append(row)
            peers[row["type"], row["local_id"], row.get("host")] = dict(
                **pin, chapter=detail["chapter"], title=detail["title"])
    if version == "definitions-2":
        origin["timestamp"] = sources.git(root, "show", "-s", "--format=%cI", rev).decode().strip()
        here = dict(library=origin["library"], commit=rev)
        origin.update(scope=dict(visible=[here, *origin["upstream"]], unknown=unknown), runtime="UNVERIFIED")
        if unknown:
            origin.update(validation="partial", status="UNVERIFIED")
    snapshot = dict(model=model["version"], definitions=rows, validation="full")
    if retired:
        if version != "definitions-2" or any(not key.strip() or key != key.strip() for key in retired):
            raise ValueError("退役清单仅支持 definitions-2 的非空身份")
        origin["retired"] = sorted(set(retired))
        snapshot["retired"] = origin["retired"]
    try:
        graph = definitions.preview(snapshot)
    except ValueError as error:
        if not unknown:
            raise
        # Without the referenced library even the visible graph may be unverifiable.
        origin["validation_error"] = str(error)
        return {}, model, origin, {}
    entities = {}
    if version == "definitions-2":
        views = {kind: view for layer in model["types"].values()
                 for view, kinds in layer.items() for kind in kinds}
        origin["perspectives"] = {key: views[item["type"]] for key, item in graph.items()}
    for key, item in sorted(graph.items()):
        host = next((target for verb, target in item["edges"] if verb == model["ownership"]["verb"]), None)
        identity = item["type"], key.rsplit("/", 1)[-1], host
        match = local.get(identity)
        if not match and version == "definitions-2":
            item.update(peers[identity])
        if match:
            row, detail = match
            evidence = [sources.evidence(root, rev, b, repositories) for b in detail.pop("bindings")]
            if version == "definitions-2":
                section = {"body": "## 详细说明\n" + detail["body"]}
                clauses = list(detail_pairs(section, "条款"))
                detail["clauses"] = sources.unique(clauses)
                local_ids = {record["local_id"] for records in row.get("attributes", {}).values()
                             if isinstance(records, list) for record in records
                             if isinstance(record, dict) and "local_id" in record}
                for local_id in local_ids | detail["clauses"].keys():
                    if f"{key}#{local_id}" in retired:
                        raise ValueError(f"不能复用退役身份 {key}#{local_id}")
            entities[key] = dict(item, **detail, declaration=row, evidence=evidence)
    if len(entities) != len(entries):
        raise ValueError("本库定义与模型返回身份不一致")
    return entities, model, origin, graph


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _document(key, entity, entities, origin):
    from modules.knowledge.instance.document.markdown import hierarchy_to_type

    views = origin["perspectives"]
    kind, view, title = entity["type"], views[key], entity["title"]
    # In definitions-2 the old system DS is DB. Application DS is a physical structure.
    names = {"DB": "Data Store", "DS": "Physical Data Structure",
             "EP": "Extension Point", "EI": "Extension Implementation"}
    profile = dict(version=1, model_version=entity["model_version"], id=key,
                   type=names.get(kind, hierarchy_to_type(kind)), title=title, description=None,
                   tags=[view, kind], timestamp=origin["timestamp"], hierarchy=kind,
                   perspective=view, layer_scope=entity["layer"])
    lines = ["---", "ontology:"]
    lines.extend(f"  {name}: {json.dumps(value, ensure_ascii=False)}" for name, value in profile.items())
    lines.extend(["---", "", "<!-- markdownlint-disable-next-line MD025 -->", f"# {title}", ""])
    same, cross = [], []
    for field, direction in (("edges", "→"), ("incoming", "←")):
        for verb, other in entity[field]:
            label = f"`{other}`"
            if other in entities:
                link = os.path.relpath(entities[other]["path"], Path(entity["path"]).parent)
                label = f"[{other}]({Path(link).as_posix()})"
            group = same if views[other] == view else cross
            group.append(f"- {direction} `{verb}` {label}")
    for heading, items in (("关系", same), ("跨视角", cross)):
        lines.extend([f"## {heading}", "", *(items or ["(none)"]), ""])
    # Preserve the exact chapter (including its H2 and embedded fences) as a literal.
    source = entity["source"]
    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", source)), default=0))
    lines.extend(["## 详细说明", "", fence + "markdown", source, fence])
    return "\n".join(lines)


def render(entities, model, origin):
    templates = {kind: f"## 标题\n- 类型: {kind}\n- ID: <局部 ID>\n" +
                 ("- 宿主: <完整身份>\n" if kind in model["ownership"]["hosts"] else "")
                 for views in model["types"].values() for kinds in views.values() for kind in kinds}
    files = {"templates.json": encode(templates)}
    for key, entity in entities.items():
        text = (_document(key, entity, entities, origin) if model["version"] == "definitions-2"
                else f"# {entity['title']}\n\n{entity['body']}")
        data = {k: v for k, v in entity.items() if k not in ("body", "source")}
        raw = text.encode() + b"\n\n```json\n" + encode(dict(id=key, **data)) + b"```\n"
        if model["version"] == "definitions-2":
            if MANUAL_BEGIN.strip() in raw or MANUAL_END.strip() in raw:
                raise ValueError(f"{key} 原文含保留的人工区标记")
            raw += b"\n" + MANUAL_BEGIN + MANUAL_END
        files[entity["path"]] = raw
    index = dict(**origin, entities=entities, hashes={k: digest(v) for k, v in files.items()})
    files["index.json"] = encode(dict(index, checksum=digest(encode(index))))
    return files


def _managed(raw):
    """Hash only reproducible bytes. A malformed boundary stays part of the diff."""
    prefix, marker, rest = raw.partition(MANUAL_BEGIN)
    if (marker and rest.endswith(MANUAL_END) and raw.count(MANUAL_BEGIN.strip()) == 1
            and raw.count(MANUAL_END.strip()) == 1):
        return prefix + marker + MANUAL_END, rest[:-len(MANUAL_END)]
    return raw, b""


def inspect(output, files, *, target=False):
    changed = []
    for name, data in files.items():
        try:
            _, raw = filesystem.read_snapshot(output, name)
            if target and name.endswith(".md"):
                raw, _ = _managed(raw)
            if raw == data:
                continue
        except FileNotFoundError:
            pass
        changed.append(name)
    return changed


def check_or_build(output, files, action, *, target=False, retired=()):
    if action in {"validate", "index", "query"}:
        return inspect(output, files, target=target)
    try:
        from modules.core.foundation.common.filesystem import transaction as tx
    except ImportError as error:
        raise ValueError("构建和导出需要包含 transaction 的 filesystem 包") from error
    if output.is_symlink() or tx.pending(output):
        raise ValueError("派生目录是链接或含未完成事务")
    baseline = tx.snapshot(output, files)
    actual = {name: old.get("sha256") if old else None for name, old in baseline.items()}
    notes = {}
    if target:
        for name in files:
            if actual[name] and name.endswith(".md"):
                stamp, raw = filesystem.read_snapshot(output, name)
                if stamp.digest != actual[name]:
                    raise ValueError(f"派生产物已变化 {name}")
                generated, notes[name] = _managed(raw)
                actual[name] = digest(generated)
    changed = [name for name in files if actual[name] != digest(files[name])]
    if action == "export":
        if changed or baseline != tx.snapshot(output, files) or tx.pending(output):
            raise ValueError(f"派生产物未同步或正在改写 {changed}")
        return []
    hashes = {}
    if baseline["index.json"]:
        if "sha256" not in baseline["index.json"]:
            raise ValueError("派生索引不是普通文件")
        _, raw = filesystem.read_snapshot(output, "index.json")
        index = json.loads(raw)
        checksum = index.pop("checksum", None)
        if checksum != digest(encode(index)) or raw != encode(dict(index, checksum=checksum)):
            raise ValueError("索引被改写")
        if index["model"] != ("definitions-2" if target else "definitions-1"):
            raise ValueError("不同模型必须使用独立派生目录")
        if set(index.get("retired", ())).difference(retired):
            raise ValueError("不能遗漏已登记的退役身份")
        hashes = index["hashes"]
        if hashes.keys() - files.keys():
            raise ValueError("遗漏声明不能推断删除")
        hashes["index.json"] = digest(raw)
    for name, old in baseline.items():
        if not old and name in hashes:
            raise ValueError(f"派生产物缺失 {name}，请在空目录重建")
        if old and ("sha256" not in old or hashes.get(name) != actual[name]):
            raise ValueError(f"未知文件或派生产物被改写 {name}")
    output.mkdir(parents=True, exist_ok=True)
    writes = {}
    for name in changed:
        data = files[name]
        if notes.get(name):
            data = data.removesuffix(MANUAL_END) + notes[name] + MANUAL_END
        writes[name] = tx.File(data)
    tx.commit(output, writes, baseline,
              validate=lambda: sources.protect_staged(output, changed))
    return changed


def main(argv, actions=("build", "index", "validate", "query", "export")):
    parser = argparse.ArgumentParser(prog="chapters")
    parser.add_argument("action", choices=actions)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--model", choices=MODELS, default="definitions-1")
    parser.add_argument("--retired", action="append", default=[], metavar="ID[#LOCAL]")
    parser.add_argument("--upstream", action="append", default=[])
    parser.add_argument("--id")
    parser.add_argument("--source", action="append", default=[])
    version = parser.add_mutually_exclusive_group(required=True)
    version.add_argument("--branch")
    version.add_argument("--commit")
    args = parser.parse_args(argv)
    try:
        rev = sources.pin(args.root, args.commit, args.branch)
        if args.output.resolve() in (args.root.resolve(), *args.root.resolve().parents) or (
            args.output.resolve().is_relative_to((args.root / "knowledge").resolve())
        ):
            raise ValueError("请选择独立派生目录")
        repositories = sources.unique([entry.split("=", 1) for entry in args.source])
        entities, model, origin, graph = _snapshot(
            args.root, rev, sorted(args.upstream), repositories, args.model, args.retired,
            allow_partial=args.action in {"query", "index"})
        changed = check_or_build(args.output, render(entities, model, origin), args.action,
                                 target=args.model == "definitions-2", retired=args.retired)
        if args.action == "query":
            if args.id in entities:
                entities = {args.id: entities[args.id]}
            elif args.model == "definitions-2" and args.id in graph:
                entities = {args.id: graph[args.id]}
            elif args.id and origin.get("status") == "UNVERIFIED":
                entities = {}
            else:
                raise ValueError(f"未找到本库身份 {args.id}")
        print(encode(dict(**origin, entities=entities, changed=changed)).decode())
        return 0
    except (ValueError, OSError, RuntimeError, TypeError, AttributeError, KeyError, ImportError) as error:
        print(encode(dict(error=str(error))).decode())
        return 1


def _review_paths(root, base, tree):
    # Inspect both sides of moves, even when diff.relative is set in local Git config.
    prefix = sources.prefix(root)
    raw = sources.git(root, "diff", "--no-relative", "--no-renames", "--name-only",
                      "--ignore-submodules=none", "-z", base, tree)
    names = []
    for path in raw.decode().split("\0")[:-1]:
        if not path.startswith(prefix):
            raise ValueError(f"超出验收范围 {path}")
        names.append(path[len(prefix):])

    # A nested library may itself have been removed in the proposed tree.
    parents = {p for name in names for p in Path(name).parents if p != Path(".")}
    if parents:
        markers = ("knowledge", ".docsconfig", "knowledge-links.yaml")
        paths = [str(p / marker) for p in parents for marker in markers]
        for version in (base, tree):
            found = sources.git(root, "--literal-pathspecs", "ls-tree", "-z", "--name-only",
                                version, "--", *paths)
            if found:
                marker = found.decode().split("\0", 1)[0]
                raise ValueError(f"嵌套库超出验收范围 {marker}")
    return names


def _prose_only(root, base, tree, names):
    for path in names:
        if not Path(path).match("knowledge/*/chapters/*.md"):
            return False
        declarations = []
        for version in (base, tree):
            raw = sources.git(root, "cat-file", "blob", f"{version}:./{path}")
            declarations.append([(row, detail["bindings"]) for row, detail in sources.sections(path, raw)])
        if declarations[0] != declarations[1]:
            return False
    return bool(names)


def _impact(root, base, tree, names, kinds, federation, repositories, moves, deletions):
    checks = {"document"}
    if not moves and not deletions and kinds == {"text"} and _prose_only(root, base, tree, names):
        return dict(checks=["document"], affected=[], visible={str(root): tree},
                    blind=[str(path) for path in federation or {}])
    visible, blind, peers = {str(root): tree}, [], []
    for path, commit in (federation or {}).items():
        try:
            rev = sources.pin(path, commit)
            sources.git(path, "cat-file", "-e", f"{rev}:./knowledge")
            entries = list(sources.read(path, rev))
        except (ValueError, OSError):
            blind.append(str(path))
        else:
            if sources.common_dir(root).samefile(sources.common_dir(path)) and sources.git(
                    path, "diff", "--name-only", rev, tree, "--", "."):
                raise ValueError("同仓关联库与暂存结果不一致，须联合复核")
            visible[str(path)] = rev
            peers.extend(row for row, _ in entries)
    scope = dict(visible=visible, blind=blind)
    if "incompatible" in kinds:
        raise ValueError("不兼容模型须联邦统一切换")
    if not kinds or kinds - {"text", "fact", "relation", "identity", "delete"}:
        checks.add("library")
        kinds.update(("identity", "relation"))
    checks.update(("definition", "bindings", "entities", "constraints"))
    upstream = [f"{path}@{rev}" for path, rev in visible.items() if path != str(root)]
    before, _, _ = resolve(root, base, upstream, repositories)
    after, model, origin = resolve(root, tree, upstream, repositories)
    affected = {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}
    for key in affected:
        old, new = before.get(key, {}), after.get(key, {})
        if old.get("edges", []) != new.get("edges", []):
            kinds.add("relation")
        if old and new and any(old["declaration"].get(k) != new["declaration"].get(k)
                               for k in ("host", "type")):
            kinds.add("identity")
    if "relation" in kinds:
        for key in list(affected):
            for item in (before.get(key), after.get(key)):
                if item:
                    affected.update(target for _, target in item["edges"] + item["incoming"])
        checks.update(("endpoints", "cardinality", "references", "derived"))
        render(after, model, origin)
    for key in after if "library" in checks else affected & after.keys():
        if any(e["status"] == "待核实" for e in after[key]["evidence"]):
            raise ValueError(f"{key} 绑定待核实")
    lost = before.keys() - after.keys()
    if lost or moves or deletions or kinds & {"identity", "delete"}:
        checks.update(("references", "dependencies", "federation"))
        if federation is None or blind:
            raise ValueError(f"联邦范围未确认或不可见 {blind}")
        if (lost != moves.keys() | deletions.keys() or moves.keys() & deletions.keys()
                or any(not auth.strip() for auth in deletions.values())
                or ("delete" in kinds and not deletions)):
            raise ValueError("缺失身份须逐项迁移或提供具体删除授权")
        previous = [v["declaration"] for k, v in before.items() if k not in deletions]
        current = [v["declaration"] for v in after.values()]
        definitions.preview(dict(model=model["version"], definitions=current + peers,
                                 previous=previous, moves=moves, validation="full",
                                 retired=list(deletions)))
    return dict(checks=sorted(checks), affected=sorted(affected), **scope)


def admit(root, branch, review, *, kinds=("fact",), federation=None, repositories=None,
          moves=None, deletions=None):
    """Check the reviewed index against the official tip without advancing it."""
    from modules.knowledge.authoring.authoring import governance

    base = sources.pin(root, branch=branch)
    tree = sources.git(root, "write-tree").decode().strip()
    if (base, tree) != (review["base"], review["tree"]):
        raise ValueError("正式版本或暂存树变化，重新验收")
    names = _review_paths(root, base, tree)
    diff = sources.git(root, "diff", "--no-relative", "--ignore-submodules=none",
                       "--no-ext-diff", "--no-textconv", "--binary", base, tree)
    if not diff:
        raise ValueError("没有拟提交差异")
    if any(line.startswith((b"+<<<<<<< ", b"+>>>>>>> ")) for line in diff.splitlines()):
        raise ValueError("暂存差异含未解决的冲突标记")
    evidence = review["sources"]
    for path, expected in evidence:
        if digest(sources.git(root, "cat-file", "blob", f"{tree}:./{path}")) != expected:
            raise ValueError("依据变化")
    if not all(review["scan_scope"].get(level) for level in governance.LEVELS):
        raise ValueError("三级冲突扫描不完整")
    gate = governance.evaluate_gate(
        sources=evidence, targets=[(base, digest(diff))], scan_scope=review["scan_scope"],
        conflicts=review.get("conflicts", ()), authorization=review["authorization"])
    if not governance.can_write(gate):
        raise ValueError(gate.result)
    impact = _impact(root, base, tree, names, set(kinds), federation, repositories or {},
                     moves or {}, deletions or {})
    if sources.pin(root, branch=branch) != base or sources.git(root, "write-tree").decode().strip() != tree:
        raise ValueError("验收期间版本变化")
    from datetime import datetime, timezone

    report = {key: review.get(key, "未核实") for key in ("requirement", "current", "target")}
    return dict(base=base, tree=tree, diff=diff.decode(), evidence=evidence,
                verified_at=review.get("verified_at", datetime.now(timezone.utc).isoformat()),
                **report, **impact)

"""Candidate chapter build and read-only views share a single model preview."""
import argparse
import hashlib
import json
from pathlib import Path

from modules.core.foundation.common import filesystem
from modules.knowledge.ontology.model.src import definitions
from . import sources


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def resolve(root, rev, upstream, repositories):
    schema = Path(definitions.__file__).parents[1] / "schemas/definitions.json"
    raw = schema.read_bytes()
    model = json.loads(raw)
    origin = dict(commit=rev, model=model["version"], model_sha256=digest(raw),
                  validation="full", library=sources.prefix(root), upstream=[])
    entries = list(sources.read(root, rev))
    local = {(r["type"], r["local_id"], r.get("host")): (r, d) for r, d in entries}
    rows = [row for row, _ in entries]
    for spec in upstream:
        path, _, commit = spec.rpartition("@")
        if not path:
            raise ValueError("上游路径为空")
        commit = sources.pin(path, commit)
        origin["upstream"].append(dict(library=sources.prefix(path), commit=commit))
        rows.extend(row for row, _ in sources.read(path, commit))
    snapshot = dict(model=model["version"], definitions=rows, validation="full")
    graph = definitions.preview(snapshot)
    entities = {}
    for key, item in sorted(graph.items()):
        host = next((target for verb, target in item["edges"] if verb == model["ownership"]["verb"]), None)
        match = local.get((item["type"], key.rsplit("/", 1)[-1], host))
        if match:
            row, detail = match
            evidence = [sources.evidence(root, rev, b, repositories) for b in detail.pop("bindings")]
            entities[key] = dict(item, **detail, declaration=row, evidence=evidence)
    if len(entities) != len(entries):
        raise ValueError("本库定义与模型返回身份不一致")
    return entities, model, origin


def digest(data):
    return hashlib.sha256(data).hexdigest()


def render(entities, model, origin):
    templates = {kind: f"## 标题\n- 类型: {kind}\n- ID: <局部 ID>\n" +
                 ("- 宿主: <完整身份>\n" if kind in model["ownership"]["hosts"] else "")
                 for views in model["types"].values() for kinds in views.values() for kind in kinds}
    files = {"templates.json": encode(templates)}
    for key, entity in entities.items():
        text = f"# {entity['title']}\n\n{entity['body']}\n\n```json\n"
        data = {k: v for k, v in entity.items() if k != "body"}
        files[entity["path"]] = text.encode() + encode(dict(id=key, **data)) + b"```\n"
    index = dict(**origin, entities=entities, hashes={k: digest(v) for k, v in files.items()})
    files["index.json"] = encode(dict(index, checksum=digest(encode(index))))
    return files


def inspect(output, files):
    changed = []
    for name, data in files.items():
        try:
            if filesystem.snapshot(output, name).digest == digest(data):
                continue
        except FileNotFoundError:
            pass
        changed.append(name)
    return changed


def check_or_build(output, files, action):
    if action in {"validate", "index", "query"}:
        return inspect(output, files)
    try:
        from modules.core.foundation.common.filesystem import transaction as tx
    except ImportError as error:
        raise ValueError("构建和导出需要包含 transaction 的 filesystem 包") from error
    if output.is_symlink() or tx.pending(output):
        raise ValueError("派生目录是链接或含未完成事务")
    baseline = tx.snapshot(output, files)
    changed = [name for name, old in baseline.items()
               if not old or old.get("sha256") != digest(files[name])]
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
        hashes = index["hashes"]
        if hashes.keys() - files.keys():
            raise ValueError("遗漏声明不能推断删除")
        hashes["index.json"] = digest(raw)
    for name, old in baseline.items():
        if not old and name in hashes:
            raise ValueError(f"派生产物缺失 {name}，请在空目录重建")
        if old and ("sha256" not in old or hashes.get(name) != old["sha256"]):
            raise ValueError(f"未知文件或派生产物被改写 {name}")
    output.mkdir(parents=True, exist_ok=True)
    tx.commit(output, {name: tx.File(files[name]) for name in changed}, baseline,
              validate=lambda: sources.protect_staged(output, changed))
    return changed


def main(argv, actions=("build", "index", "validate", "query", "export")):
    parser = argparse.ArgumentParser(prog="chapters")
    parser.add_argument("action", choices=actions)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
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
        entities, model, origin = resolve(args.root, rev, sorted(args.upstream), repositories)
        changed = check_or_build(args.output, render(entities, model, origin), args.action)
        if args.action == "query":
            if args.id not in entities:
                raise ValueError(f"未找到本库身份 {args.id}")
            entities = {args.id: entities[args.id]}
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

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

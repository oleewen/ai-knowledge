"""D10 以流程为单位核实阶段材料，按 SOLUTION 和 BS 查询。"""
import hashlib
import json
import os
import re
import tempfile
from datetime import date
from pathlib import Path

from modules.knowledge.federation.links import config_values
from modules.knowledge.instance.document.markdown import entity_relpath, iter_bundle_markdown_files
from modules.knowledge.ontology.model import frontmatter
from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
from modules.knowledge.ontology.query.business_solution import candidate_to_fact


def _hosts(docs):
    hosts = {}
    for layer, root in docs.items():
        if config_values(root.parent / ".docsconfig").get("KNOWLEDGE_TYPE") != layer:
            raise ValueError(f"库层级不符 {root}")
        for path in iter_bundle_markdown_files(root / "knowledge"):
            match = frontmatter.FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
            if not match:
                continue
            meta = frontmatter.parse(match[1]).get("ontology")
            if not isinstance(meta, dict) or meta.get("model_version") != "v2":
                continue
            key = parse_ontology_profile({"ontology": meta}).id
            if key in hosts:
                raise ValueError(f"重复主定义 {key}")
            hosts[key] = layer, meta, path
    return hosts


def _candidate(hosts, source):
    raw = source.read_bytes()
    item = json.loads(raw)
    bs, bp = item["bs"], item["process"]
    if bp in hosts:
        layer, meta, _ = hosts[bp]
    else:
        layer, meta = "business", item["draft"]
        if (not re.fullmatch(r"BP-[A-Z0-9-]+", bp) or meta.get("model_version") != "v2"
                or "solution_facts" in meta or parse_ontology_profile({"ontology": meta}).id != bp):
            raise ValueError(f"流程草案不符 {bp}")
    if (layer != "business" or meta["hierarchy"] != "BP" or meta.get("main_definition_bs") != bs
            or hosts[bs][0] != "enterprise" or hosts[bs][1]["hierarchy"] != "BS"):
        raise ValueError(f"流程归属不符 {bs} {bp}")
    evidence = item.get("evidence", [])
    valid = all(e.get("ref", "").strip() and e.get("kind") in
                {"enterprise_target", "policy", "interview", "system"} and
                (e["kind"] != "system" or hosts.get(e["ref"], [None])[0] in {"system", "application"})
                for e in evidence)
    approved = bool(valid and item.get("approved_by", "").strip() and
                    item.get("requirement", "").strip() and item.get("effective"))
    if approved:
        item["effective"] = date.fromisoformat(item["effective"]).isoformat()
    row = candidate_to_fact(dict(item, id=bp), approved=approved, evidence=evidence)
    snapshot = hashlib.sha256(raw)
    for entry in evidence:
        if entry.get("kind") == "system" and entry.get("ref") in hosts:
            snapshot.update(hashlib.sha256(hosts[entry["ref"]][2].read_bytes()).digest())
    row.update(source=source.name, revision=snapshot.hexdigest())
    for field in ("requirement", "approved_by", "effective", "deployment", "operation", "manual_difference"):
        row[field] = item.get(field) if row["status"] == "confirmed" else None
    return item, row


def inspect_solution(docs, solution, sources):
    hosts = _hosts(docs)
    result = {}
    for source in sources:
        item, row = _candidate(hosts, source)
        if item["solution"] != solution:
            continue
        group = result.setdefault(item["bs"], {})
        if row["id"] in group:
            raise ValueError(f"重复候选 {row['id']}")
        group[row["id"]] = row
    for bp, (layer, meta, _) in hosts.items():
        if layer != "business" or meta["hierarchy"] != "BP":
            continue
        fact = json.loads(meta.get("solution_facts", "{}")).get(solution)
        if fact is None:
            continue
        bs = meta["main_definition_bs"]
        if fact["id"] != bp or fact["bs"] != bs:
            raise ValueError(f"归档身份不符 {bp}")
        staged = result.setdefault(bs, {}).get(bp)
        fact["status"] = "RECHECK"
        if staged:
            if (staged["status"] == "confirmed" and staged["revision"] == fact["revision"]
                    and staged["source"] == fact["source"]):
                fact["status"] = "archived"
            else:
                fact["pending"] = staged
        fact["summary"] = f"{bp} · {fact['requirement']} · {fact['effective']}"
        result.setdefault(bs, {})[bp] = fact
    return result


def archive(docs, source, *, authorized, gate, revision):
    """调用方传入当前写入授权、冲突扫描结论与已复核来源版本。"""
    if authorized is not True or gate != "PASS":
        return "BLOCKED"
    hosts = _hosts(docs)
    item, row = _candidate(hosts, source)
    if row["status"] != "confirmed":
        return "BLOCKED"
    if revision != row["revision"]:
        return "RECHECK"
    bp = row["id"]
    original = None
    if bp in hosts:
        _, meta, path = hosts[bp]
        original = path.read_bytes()
        text = original.decode()
    else:
        path = docs["business"] / entity_relpath("business", bp, bundle="business")
        if not path.resolve().is_relative_to((docs["business"] / "knowledge").resolve()):
            raise ValueError(f"流程路径越界 {path}")
        profile = parse_ontology_profile({"ontology": item["draft"]})
        text = render_ontology_profile(profile) + (
            f"<!-- markdownlint-disable-next-line MD025 -->\n# {profile.title}\n\n## 关系\n\n"
            f"## 跨视角\n\n## 详细说明\n\n{profile.description}\n")
        meta = frontmatter.parse(frontmatter.FRONTMATTER_RE.match(text)[1])["ontology"]
    match = frontmatter.FRONTMATTER_RE.match(text)
    if not match or frontmatter.parse(match[1]).get("ontology") != meta:
        return "RECHECK"
    facts = json.loads(meta.get("solution_facts", "{}"))
    solution = item["solution"]
    row.update(bs=item["bs"])
    row.pop("writes")
    if facts.get(solution) == row:
        return "DUPLICATE"
    facts[solution] = row
    newline = "\r\n" if text.startswith("---\r") else "\n"
    lines = [line for line in match[1].splitlines() if not line.startswith("  solution_facts:")]
    index = lines.index("ontology:") + 1
    value = json.dumps(json.dumps(facts, ensure_ascii=False), ensure_ascii=False)
    lines.insert(index, "  solution_facts: " + value)
    header = newline.join(lines)
    if frontmatter.parse(header)["ontology"] != dict(meta, solution_facts=json.loads(value)):
        raise ValueError("归档格式不可逆")
    parse_ontology_profile(frontmatter.parse(header))
    updated = text[:match.start(1)] + header + text[match.end(1):]
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as stage:
        temp = Path(stage) / "draft"
        temp.write_bytes(updated.encode())
        if _candidate(hosts, source)[1]["revision"] != revision:
            return "RECHECK"
        if original is None:
            try:
                os.link(temp, path)
            except FileExistsError:
                return "BLOCKED"
            return "ARCHIVED"
        temp.chmod(path.stat().st_mode)
        if path.read_bytes() != original:
            return "RECHECK"
        os.replace(temp, path)
    return "ARCHIVED"

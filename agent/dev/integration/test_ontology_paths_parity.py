"""三条校验路径的关系判定一致性。

统一校验（knowledge_validation）、kn-ontology 的 validate.py 与 engine CLI 各自读同一份
领域 schema（领域类 + 领域关系）。本用例用同一夹具喂三条路径，断言关系违规集合一致：
允许边、缺反向边、只声明反向动词、端点类型不符四类场景。

统一校验另有「未覆盖联邦入边」的保守语义，合规场景整体状态为 INCOMPLETE，因此一致性
以关系违规集合为准，不以整体状态为准。

匹配与派生语义由 `modules/knowledge/ontology/model/edge_rules.py` 统一提供；
`SharedEdgeContractTests` 另做两侧函数的逐组合比对，防止再次各写一份。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
AGENT = REPO / "agent"
TOOLS = AGENT / "dev" / "tooling" / "tools"
META_SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
VALIDATE_PY = AGENT / "modules/knowledge/ontology/cli/scripts/validate.py"
ENGINE_CLI = AGENT / "modules/knowledge/ontology/engine/cli/main.py"
for _path in (str(AGENT), str(HERE), str(TOOLS)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

_VIOLATION_MARKERS = ("不允许", "缺少", "未知或退役")

# 场景：名称、收费单关系、结算单关系、结算单类型、期望的关系违规（rule → 次数）
SCENARIOS = (
    ("allowed", "- settles_to: VC-ST\n", "- settled_by: VC-CB\n", "Settlement", {}),
    ("missing-reverse", "- settles_to: VC-ST\n", "", "Settlement", {"relations.reverse": 1}),
    ("missing-forward", "", "- settled_by: VC-CB\n", "Settlement", {"relations.reverse": 1}),
    ("wrong-endpoint", "- settles_to: VC-ST\n", "- settled_by: VC-CB\n", "ChargeBill",
     {"relations.allowed": 2}),
)


def _domain_document() -> dict:
    meta = json.loads(META_SCHEMA.read_text(encoding="utf-8"))
    return {
        "version": "2.0.0",
        "ontology_id": "ai-knowledge/domain/test-repo",
        "namespace": "urn:ai-knowledge:domain:test-repo:",
        "extends": {
            "id": meta["ontology_id"],
            "version": meta["version"],
            "sha256": hashlib.sha256(META_SCHEMA.read_bytes()).hexdigest(),
        },
        "classes": {
            "ChargeBill": {"hierarchy": "VC", "subClassOf": "meta:VC", "label": "收费单"},
            "Settlement": {"hierarchy": "VC", "subClassOf": "meta:VC", "label": "结算单"},
        },
        "properties": {"meta": {}, "data": {}, "relations": {
            "settles_to": {"verb": "settles_to", "reverse": "settled_by", "label": "结算至",
                           "description": "收费单结算到结算单",
                           "domain": "ChargeBill", "range": "Settlement"},
        }},
        "relations": {}, "constraints": {}, "cardinality": {}, "profiles": {},
        "behaviors": {}, "axioms": {}, "build": {},
    }


def _write_entity(docs: Path, entity_id: str, type_id: str, relations: str = "") -> None:
    path = docs / "knowledge" / "business" / "VC" / entity_id / f"{entity_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\nontology:\n  version: 1\n"
        f'  id: "{entity_id}"\n  type: "{type_id}"\n  title: "{entity_id}"\n'
        '  description: "已核实。"\n'
        '  tags: ["data", "VC"]\n'
        '  timestamp: "2026-12-10T00:00:00+08:00"\n'
        "  hierarchy: VC\n  responsibility_org: 结算中心\n"
        "---\n<!-- markdownlint-disable-next-line MD025 -->\n"
        f"# {entity_id}\n\n## 关系\n\n{relations}\n## 跨视角\n\n## 详细说明\n\n内容\n",
        encoding="utf-8",
    )


def _workspace(tmp: str, bill_relations: str, settlement_relations: str, settlement_type: str) -> Path:
    base = Path(tmp)
    docs = base / "repo" / "docs"
    (docs / "ontology").mkdir(parents=True)
    (docs / "ontology" / "schema.json").write_text(
        json.dumps(_domain_document(), ensure_ascii=False), encoding="utf-8")
    (base / "agents").mkdir()
    (base / "agents" / "configs").write_text(f"WORK_SPACE={base}\n", encoding="utf-8")
    (base / "repo" / ".docsconfig").write_text(
        f"AGENT_ROOT={base}\nAGENT_DIR=agents\nREPO_DIR=repo\nDOC_DIR=docs\nKNOWLEDGE_TYPE=enterprise\n",
        encoding="utf-8")
    _write_entity(docs, "VC-CB", "ChargeBill", bill_relations)
    _write_entity(docs, "VC-ST", settlement_type, settlement_relations)
    return docs


def _payload(result: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:  # pragma: no cover - 仅在入口崩溃时触发
        raise AssertionError(f"路径未输出 JSON：rc={result.returncode} stderr={result.stderr[-500:]}") from exc


def _bash5() -> str | None:
    """统一校验的配置解析需要 Bash 5+；按仓库 env.sh 的候选顺序只读探测。"""
    candidates = (
        os.environ.get("KNOWLEDGE_VALIDATION_BASH"),
        os.environ.get("BASH5"),
        os.environ.get("TEST_BASH5"),
        "/opt/homebrew/bin/bash",
        "/usr/local/bin/bash",
        shutil.which("bash"),
    )
    for candidate in candidates:
        if not candidate:
            continue
        path = candidate if os.path.isabs(candidate) else shutil.which(candidate)
        if not path or not os.access(path, os.X_OK):
            continue
        probe = subprocess.run([path, "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True)
        if probe.returncode == 0:
            return path
    return None


def _run_paths(docs: Path, bash5: str | None = None) -> dict[str, dict]:
    env = {**os.environ, "PYTHONPATH": str(AGENT), "PYTHONDONTWRITEBYTECODE": "1"}
    if bash5:
        env["KNOWLEDGE_VALIDATION_BASH"] = bash5
    unified_code = (
        "import json, sys; sys.path.insert(0, %r);"
        "from knowledge_validation import core;"
        "print(json.dumps(core.validate(%r, %r, 'enterprise'), ensure_ascii=False))"
    ) % (str(TOOLS), str(docs), str(docs))
    unified = subprocess.run([sys.executable, "-B", "-c", unified_code],
                             capture_output=True, text=True, env=env)
    validate_py = subprocess.run(
        [sys.executable, "-B", str(VALIDATE_PY), "--docs-dir", str(docs),
         "--perspective", "business", "--json"],
        capture_output=True, text=True, env=env)
    engine_cli = subprocess.run(
        [sys.executable, "-B", str(ENGINE_CLI), "validate", "--docs-dir", str(docs),
         "--perspective", "business", "--json"],
        capture_output=True, text=True, env=env)
    return {
        "unified": _payload(unified),
        "validate_py": _payload(validate_py),
        "engine_cli": _payload(engine_cli),
    }


def _violations(path: str, payload: dict) -> dict[str, int]:
    """关系违规计数（rule → 次数）；两条路径的输出形态不同，先归一再比。"""
    counts: dict[str, int] = {}
    if path == "unified":
        for check in payload.get("checks", []):
            rule = str(check.get("rule") or "")
            if rule.startswith("relations.") and check.get("status") == "FAIL":
                counts[rule] = counts.get(rule, 0) + 1
        return counts
    for message in payload.get("messages", []):
        text = str(message)
        rule = text.split(":", 1)[0].strip()
        if rule.startswith("relations.") and any(marker in text for marker in _VIOLATION_MARKERS):
            counts[rule] = counts.get(rule, 0) + 1
    return counts


class OntologyPathParityTests(unittest.TestCase):
    def test_three_paths_agree_on_relation_verdicts(self):
        bash5 = _bash5()
        if bash5 is None:
            self.skipTest("需要 Bash 5+：统一校验的配置解析依赖它")
        for name, bill, settlement, settlement_type, expected in SCENARIOS:
            with self.subTest(scenario=name), tempfile.TemporaryDirectory(prefix=f"parity-{name}-") as tmp:
                results = _run_paths(_workspace(tmp, bill, settlement, settlement_type), bash5)
                for path, payload in results.items():
                    self.assertEqual(_violations(path, payload), expected,
                                     f"{name}/{path}: {payload.get('messages') or payload.get('checks')}")
                    status = payload.get("status")
                    if expected:
                        self.assertEqual(status, "FAIL", f"{name}/{path}")
                    elif path == "unified":
                        self.assertIn(status, ("PASS", "INCOMPLETE"), f"{name}/{path}")
                    else:
                        self.assertEqual(status, "PASS", f"{name}/{path}")


class SharedEdgeContractTests(unittest.TestCase):
    """engine 与统一校验的允许边匹配必须逐组合一致，且都指向同一份共用契约。"""

    def test_both_sides_resolve_the_same_contract_module(self):
        from modules.knowledge.ontology.engine import graph
        from modules.knowledge.ontology.model import edge_rules
        from knowledge_validation import relations

        self.assertIs(relations._edge_rules(), edge_rules)
        self.assertIs(graph.normalize_kind, edge_rules.normalize_kind)
        self.assertIs(graph.edge_allowed, edge_rules.edge_allowed)

    def test_engine_and_unified_validator_derive_the_same_tables(self):
        """允许边、反向动词与跨层例外表必须逐项一致；两侧各派生一份就会漂移。"""
        from modules.knowledge.ontology.engine import graph
        from knowledge_validation import rules_loader

        rules_loader.use_current_model()
        meta = json.loads(META_SCHEMA.read_text(encoding="utf-8"))
        engine_allowed, engine_inverse, engine_back, engine_one = graph._relation_rules(meta)

        self.assertEqual({verb: set(edges) for verb, edges in engine_allowed.items()},
                         {verb: set(edges) for verb, edges in rules_loader.load_allowed().items()})
        self.assertEqual(engine_inverse, rules_loader.load_inverse())
        self.assertEqual(engine_back, rules_loader.load_cross_layer_backwrite())
        self.assertEqual(engine_one, rules_loader.load_cross_layer_oneside())

    def test_engine_and_unified_validator_match_identically(self):
        from modules.knowledge.ontology.engine import graph
        from knowledge_validation import relations

        allowed = {
            "implements_to": {("ENT", "DS")},
            "settles_to": {("ChargeBill", "Settlement")},
        }
        kinds = (("ENT", None), ("VC", "ChargeBill"), ("BSD-L1", None), ("BSD1", None), ("", ""))
        for verb in sorted(allowed):
            for source_kind, source_domain in kinds:
                for target_kind, target_domain in kinds:
                    with self.subTest(verb=verb, source=(source_kind, source_domain),
                                      target=(target_kind, target_domain)):
                        engine = graph._allowed_for(
                            verb, allowed,
                            {"hierarchy": source_kind, "type": source_domain or ""},
                            {"hierarchy": target_kind, "type": target_domain or ""},
                        )
                        unified = relations._allowed_edge(
                            allowed, verb, source_kind, target_kind, source_domain, target_domain)
                        self.assertEqual(engine, unified)


if __name__ == "__main__":
    unittest.main()

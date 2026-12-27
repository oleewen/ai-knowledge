"""核对仓库中直接供读者使用的 Markdown 和技能清单。"""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
SKILLS = ROOT / "agent/skills"


class KnowledgeFreshnessTests(unittest.TestCase):
    def test_template_entities_with_local_parents(self):
        """只在临时副本登记父层，验证模板实体能沿样例链解析。"""
        if __package__:
            from .test_four_layer_federation import FourLayerFixture, LAYERS, UNIFIED_CLI, _bash5
        else:
            from test_four_layer_federation import FourLayerFixture, LAYERS, UNIFIED_CLI, _bash5

        with tempfile.TemporaryDirectory() as tmp:
            fixture = FourLayerFixture(tmp, samples=(), domain=False)
            for index, layer in enumerate(LAYERS):
                root = fixture.roots[layer]
                docs = root / "docs"
                shutil.copytree(ROOT / layer / "knowledge", docs / "knowledge", dirs_exist_ok=True)
                links = []
                if index:
                    parent = LAYERS[index - 1]
                    links.append(dict(type="parent", path="${WORK_SPACE}/" + parent, dir="docs",
                                      repository=f"https://example.org/{parent}.git"))
                (docs / "knowledge-links.yaml").write_text(yaml.safe_dump({"links": links}))
                files = [p for p in docs.rglob("*.md") if "ontology:" in p.read_text()]
                self.assertTrue(files, layer)
                cmd = [_bash5(), str(UNIFIED_CLI), "--repo", str(root), "--json"]
                for path in files:
                    cmd.extend(["--file", str(path)])
                run = fixture.run(cmd)
                self.assertIn(run.returncode, (0, 2), run.stdout or run.stderr)
                checks = json.loads(run.stdout)["checks"]
                # 仅允许已知的样例证据缺口，新增缺口须逐项审查。
                pending = {
                    "technology.runtime_evidence": {"MW-CACHE", "MW-EXAMPLE", "CMP-EXAMPLE"},
                }
                if layer == "application":
                    examples = {Path(c["object"]).stem for c in checks
                                if c["rule"] == "technology.runtime_evidence"
                                and c["status"] == "UNVERIFIED"}
                    self.assertEqual(examples, pending["technology.runtime_evidence"])
                coverage = {"identity.federation_unique", "relations.federation_coverage"}
                for check in checks:
                    self.assertNotIn(check["status"], {"FAIL", "NOT_RUN"}, check)
                    if check["status"] == "UNVERIFIED" and check["rule"] not in coverage:
                        self.assertIn(Path(check["object"]).stem, pending.get(check["rule"], set()), check)

            from modules.knowledge.federation.system_controls import trace_rules

            result = trace_rules(fixture.roots["business"] / "docs",
                                 [fixture.roots["system"] / "docs"], "SR-EXAMPLE")
            rule = result["rules"]["SR-EXAMPLE"]
            self.assertEqual((rule["product"], rule["uc"], rule["entry"]),
                             ("PD-EXAMPLE", "UC-EXAMPLE", "AC-EXAMPLE"))

    def test_skill_catalog(self):
        catalog = (SKILLS / "README.md").read_text().split("| **合计**")[0]
        listed = re.findall(r"`([a-z][a-z-]+)`", catalog.split("| 命令族 |")[1])
        self.assertCountEqual(listed, [p.parent.name for p in SKILLS.glob("*/SKILL.md")])
        self.assertEqual(set(listed), {p.parent.name for p in SKILLS.glob("*/manifest.yaml")})

    def test_index_contracts(self):
        for layer in ("", "enterprise", "business", "system", "application"):
            path = ROOT / layer / "INDEX-GUIDE.md"
            guide = path.read_text()
            anchors = re.findall(r"^<!-- sdx-indexing:indexing_finished_ms=\d+ -->$", guide, re.M)
            self.assertEqual(len(anchors), 1, path)
            if layer:
                markers = re.findall(r"<!-- docs-build:entity-index:(begin|end) -->", guide)
                self.assertEqual(markers, ["begin", "end"], path)

    def test_entry_commands(self):
        for path in ROOT.glob("*.md"):
            for script in re.findall(r"(?:bash|python3(?: -B)?) (agent/[\w./-]+)", path.read_text()):
                self.assertTrue((ROOT / script).is_file(), f"{path.name}: {script}")

    def test_document_references(self):
        errors = []
        for path in ROOT.rglob("*.md"):
            rel = path.relative_to(ROOT)
            if any(x.startswith(".") or x in {"assets", "fixtures", "node_modules"}
                   for x in rel.parts):
                continue
            fence = None
            for n, line in enumerate(path.read_text().splitlines(), 1):
                marker = re.match(r"^\s*(`{3,}|~{3,})", line)
                if marker and fence is None:
                    fence = marker[1]
                    continue
                if fence:
                    if line.strip().startswith(fence):
                        fence = None
                    continue
                for target in re.findall(r"\]\(([^)# ]+)", line):
                    if re.match(r"^(?:/|[a-zA-Z][\w+.-]*:)", target):
                        continue
                    if not (path.parent / target).exists():
                        errors.append(f"{rel}:{n} {target}")
                if "docs-*" in line or "scripts/indexing.sh" in line:
                    errors.append(f"{rel}:{n} 旧入口")
        self.assertFalse(errors, errors)

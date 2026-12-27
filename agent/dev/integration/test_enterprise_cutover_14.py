"""工单 14，企业切换只在隔离副本演练。"""
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_four_layer_federation import FourLayerFixture, ROOT, UNIFIED_CLI, _bash5
from modules.knowledge.federation.identity_migration import preview, verify_snapshot
from modules.knowledge.federation.identity_contract import query_identity


BASE = "1906be52a8ec49bd76cbe351a9b4f40ef48ff47f"


def baseline_overview():
    return subprocess.check_output(["git", "show", BASE + ":enterprise/knowledge/overview/NAME-overview.md"],
                                   cwd=ROOT, text=True)


class EnterpriseCutoverTests(unittest.TestCase):
    def test_governance_layers(self):
        with TemporaryDirectory() as tmp:
            fx = FourLayerFixture(tmp, samples=())
            owner = fx.roots["enterprise"]
            docs = owner / "docs"
            bi = "knowledge/business/BI/BI-ORDER.md"
            (docs / bi).parent.mkdir(parents=True)
            (docs / bi).write_bytes((ROOT / "enterprise" / bi).read_bytes())
            standalone = query_identity(docs, "BI-ORDER")
            cfg = owner / ".docsconfig"
            cfg.write_text(cfg.read_text().replace("KNOWLEDGE_TYPE=enterprise", "KNOWLEDGE_TYPE=meta"))
            with self.assertRaises(ValueError):
                query_identity(docs, "BI-ORDER")
            meta = docs.rename(owner / "enterprise")
            self.assertEqual(standalone["dimensions"], query_identity(meta, "BI-ORDER")["dimensions"])
            cfg.write_text(cfg.read_text().replace("=meta", "=unknown"))
            with self.assertRaises(ValueError):
                query_identity(meta, "BI-ORDER")

    def test_full_preview(self):
        with TemporaryDirectory() as tmp:
            fx = FourLayerFixture(tmp, samples=(), domain=False)
            for layer, root in fx.roots.items():
                shutil.copytree(ROOT / layer / "knowledge", root / "docs/knowledge", dirs_exist_ok=True)
            enterprise = fx.roots["enterprise"]
            command = [_bash5(), str(UNIFIED_CLI), "--repo", str(enterprise), "--json"]
            # 复制元库模板时，外链必须仍解析到正在运行的 Agent 白名单原件。
            meta = Path("agent/modules/knowledge/instance/contracts/perspective-meta.md")
            (enterprise / meta).parent.mkdir(parents=True)
            (enterprise / meta).symlink_to(ROOT / meta)
            run = fx.run(command)
            self.assertIn(run.returncode, (0, 2), run.stderr or run.stdout[:300])
            checks = json.loads(run.stdout)["checks"]
            self.assertEqual([], [r for r in checks if r["status"] == "FAIL"])
            self.assertEqual(4, sum(r["rule"] == "references.target" and
                                    "perspective-meta.md#" in r["evidence"] for r in checks))
            roots = list(fx.roots.values())
            tech = fx.base / "technology-service"
            shutil.copytree(ROOT / "agent/dev/integration/fixtures/technology-service/docs", tech / "docs")
            (tech / ".docsconfig").write_text(
                (fx.roots["business"] / ".docsconfig").read_text().replace(
                    "REPO_DIR=business", "REPO_DIR=technology-service"))
            roots.append(tech)
            report = preview(roots)
            self.assertFalse(report["blockers"], report["blockers"])
            self.assertFalse(report["uncovered"])
            self.assertTrue({"BSD-EXAMPLE", "PL-PLATFORM-EXAMPLE", "TC-EXAMPLE",
                             "BS-EXAMPLE", "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE"} <= set(report["unchanged"]))
            self.assertFalse(verify_snapshot(roots, report)["blockers"])

    def test_published_chapters(self):
        enterprise = ROOT / "enterprise"
        knowledge = enterprise / "knowledge"
        design = (enterprise / "DESIGN.md").read_text()
        archive = (knowledge / "overview/NAME-overview.md").read_text()
        for layer in ("business", "system", "application"):
            for path in (ROOT / layer / "knowledge").rglob("*.md"):
                for view, name in re.findall(r"企业层 (\w+) · ([a-z-]+)", path.read_text()):
                    self.assertTrue((knowledge / view / "chapters" / f"{name}.md").is_file(), path)
        rows = []
        for view, name, count in (("business", "业务", 9), ("product", "产品", 5),
                                  ("application", "应用", 5), ("data", "数据", 7),
                                  ("technical", "技术", 8)):
            folder = knowledge / view
            chapters = re.findall(rf"^\| {name} \| (.+?) \| `([\w-]+\.md)` \|$", design, re.M)
            self.assertEqual(count, len(chapters))
            self.assertEqual({file for _, file in chapters},
                             {p.name for p in (folder / "chapters").glob("*.md")})
            self.assertEqual(chapters, re.findall(
                r"^\| ([^|]+) \| .*?\]\(chapters/([^)]+)\)", (folder / "README.md").read_text(), re.M))
            for title, file in chapters:
                page = (folder / "chapters" / file).read_text()
                self.assertEqual([title], re.findall(r"^# (.+)$", page, re.M))
                sections = re.findall(r"^## (.+)$", page, re.M)
                self.assertTrue(sections)
                for section in sections:
                    anchor = section.lower().replace("/", "").replace(" ", "-")
                    path = f"../{view}/chapters/{file}"
                    rows.append(f"| [{title}]({path}) | [{section}]({path}#{anchor}) |")
        self.assertEqual(rows, [line.rsplit("|", 2)[0] + "|" for line in archive.splitlines()
                                if "/chapters/" in line])

    def test_migrate_archive(self):
        from enterprise_cutover_14 import migrate_archive
        from modules.knowledge.federation.identity_migration import archive_rows
        folder = ROOT / "enterprise/knowledge/overview"
        template = (folder / "NAME-overview.md").read_text()
        routing = (folder / "chapter-mapping.md").read_text()
        original = baseline_overview()
        self.assertEqual(73, original.count("| — |"))
        deltas = [f"[{'AUD'[i % 3]}] 第{i}行 \\| 依据" for i in range(73)]
        pending = iter(deltas)
        source = re.sub(r"\| — \|", lambda _: f"| {next(pending)} |", original)
        result = migrate_archive(source, template, routing)
        rows = list(archive_rows("new", result))
        self.assertEqual(95, len(rows))
        self.assertCountEqual(deltas, [r["delta"] for r in rows if r["delta"] != "—"])
        by_delta = {row["delta"]: row["subtitle"] for row in rows}
        for old, delta in zip(archive_rows("old", original), deltas, strict=True):
            self.assertEqual(old["subtitle"].split("#")[1], by_delta[delta].split("#")[1])
        for old, new, mapping in [(source, template.replace("—", "[A] 其他", 1), routing),
                                  (source, template, routing.replace("背景与愿景", "未知", 1)),
                                  (source, template, routing + routing)]:
            with self.assertRaises(ValueError):
                migrate_archive(old, new, mapping)

    def test_rollback_skips_external_change(self):
        from enterprise_cutover_14 import switch
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            paths = [base / name for name in ("modified", "moved", "changed", "new")]
            before = {path: b"before" for path in paths[:3]}
            for path, raw in before.items():
                path.write_bytes(raw)
            after = {path: b"candidate" for path in paths if path != paths[1]}
            protected = []
            with self.assertRaisesRegex(ValueError, "断链"):
                with switch(before, after, base / "history", protected):
                    paths[2].write_bytes(b"external")
                    raise ValueError("断链")
            self.assertEqual([paths[2]], protected)
            self.assertEqual(b"external", paths[2].read_bytes())
            self.assertEqual(b"before", paths[0].read_bytes())
            self.assertEqual(b"before", paths[1].read_bytes())
            self.assertFalse(paths[3].exists())
            with self.assertRaisesRegex(ValueError, "外改"):
                with switch(before, after, base / "retry", []):
                    self.fail("不得覆盖外改")

    def test_rehearsal(self):
        self.rehearse(drift=False)

    def test_approved_original_change_refuses_cutover(self):
        self.rehearse(drift=True)

    def rehearse(self, *, drift):
        from enterprise_cutover_14 import migrate_archive, switch
        from modules.knowledge.indexing.navigation import render_entity_index_block
        from modules.knowledge.ontology.query.value_responsibility import query

        with TemporaryDirectory() as tmp:
            fx = FourLayerFixture(tmp, samples=(), domain=False)
            roots = list(fx.roots.values())
            enterprise = fx.roots["enterprise"] / "docs"
            archive = enterprise / "knowledge/overview/NAME-overview.md"
            target = {}
            # 取历史树中原始文件，不从候选反推原表或旧关系。
            tree = subprocess.check_output(["git", "archive", BASE, *(
                layer + "/knowledge" for layer in fx.roots)], cwd=ROOT)
            with tarfile.open(fileobj=io.BytesIO(tree)) as files:
                for member in files:
                    if member.isfile():
                        layer, relative = member.name.split("/", 1)
                        path = fx.roots[layer] / "docs" / relative
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(files.extractfile(member).read())
            for layer, root in fx.roots.items():
                for path in (ROOT / layer / "knowledge").rglob("*.md"):
                    target[root / "docs" / path.relative_to(ROOT / layer)] = path.read_bytes()
            tech = fx.base / "technology-service"
            (tech / "docs/knowledge").mkdir(parents=True)
            (tech / ".docsconfig").write_text(
                (fx.roots["business"] / ".docsconfig").read_text().replace(
                    "REPO_DIR=business", "REPO_DIR=technology-service"))
            platform = ROOT / "agent/dev/integration/fixtures/technology-service/docs"
            for path in platform.rglob("*.md"):
                target[tech / "docs" / path.relative_to(platform)] = path.read_bytes()
            roots.append(tech)

            def snapshot():
                return {p: p.read_bytes() for root in roots for p in (root / "docs").rglob("*.md")}

            def edges(report):
                return {(edge["consumer"], edge["relation"], row["id"])
                        for row in report["sources"] for edge in row["inbound"]}

            archive.write_text(archive.read_text().replace("| — |", "| [U] 待复核愿景 |", 1))
            before = snapshot()
            initial = preview(roots)
            sources = {row["id"]: row for row in initial["sources"]}
            api = "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE"
            pl = "PL-PLATFORM-EXAMPLE"
            self.assertEqual({api, pl, "BSD-EXAMPLE", "BS-EXAMPLE", "TC-EXAMPLE"},
                             {b["id"] for b in initial["blockers"]})
            self.assertEqual(42, len(sources))
            self.assertEqual(78, len(edges(initial)))
            bsd = Path(sources["BSD-EXAMPLE"]["path"])
            self.assertIn('hierarchy: "BSD-L1"', bsd.read_text())
            self.assertIn("parent: [BD-EXAMPLE]", bsd.read_text())
            corrected = before[bsd].replace(b"  version: 1", b"  version: 1\n  model_version: v2")
            review = {
                "BS-EXAMPLE": dict(decisions={"solution": "保留交易，技术服务供给归 BS-TECH"}),
                pl: dict(decisions={"platform": "BS-TECH 隔离业务库保留产品线与目录"}),
                "TC-EXAMPLE": dict(decisions={"technology": "保留 MW-EXAMPLE 的主库绑定"}),
                api: dict(host="APP-EXAMPLE/MS-EXAMPLE", primary="AS-EXAMPLE"),
            }
            for key, decision in review.items():
                decision.update(source_version=BASE, evidence="14 交易、主库与创建入口逐项核对",
                                sha256=sources[key]["sha256"])
            target[archive] = migrate_archive(archive.read_text(), target[archive].decode(),
                                              target[archive.with_name("chapter-mapping.md")].decode()).encode()
            prepared = {**before, bsd: corrected}
            for attempt in (("drift",) if drift else ("fault", "retry")):
                self.assertEqual(before, snapshot())
                self.assertEqual(initial, preview(roots))
                protected = []
                try:
                    with switch(before, prepared, fx.base / attempt, protected) as advance:
                        approved = preview(roots, review)
                        self.assertFalse(approved["blockers"], approved["blockers"])
                        self.assertFalse(approved["uncovered"])
                        self.assertEqual(prepared, snapshot())
                        if drift:
                            archive.write_bytes(before[archive] + b"external edit\n")
                        verified = verify_snapshot(roots, approved, review)
                        if verified["blockers"]:
                            self.assertEqual([str(archive)], [row["path"] for row in verified["changes"]])
                            raise ValueError("批准后原件变化")
                        candidate = target.copy()
                        if attempt == "fault":
                            candidate.pop(enterprise / "knowledge/business/EC/EC-EXAMPLE.md")
                        advance(candidate)
                        result = preview(roots)
                        current = {row["id"]: Path(row["path"]) for row in result["sources"]}
                        if "EC-EXAMPLE" not in current:
                            raise ValueError("断链 EC-EXAMPLE")
                        self.assertFalse(result["blockers"], result["blockers"])
                        self.assertFalse(verify_snapshot(roots, result)["blockers"])
                        self.assertEqual(target, snapshot())
                        self.assertTrue(sources.keys() <= current.keys())
                        for row in approved["mappings"]:
                            self.assertEqual(fx.roots[row["target_layer"]] / "docs" / row["target_path"],
                                             current[row["source"]])
                        self.assertEqual(edges(initial) - edges(result), {
                            ("VC-EXAMPLE", "implemented_by", "EC-EXAMPLE"),
                            ("EC-EXAMPLE", "implements_to", "VC-EXAMPLE"),
                            (pl, "parent", "BS-EXAMPLE")})
                        self.assertIn((pl, "parent", "BS-TECH"), edges(result))
                        self.assertTrue(current[pl].is_relative_to(tech))
                        impact = query(fx.roots["enterprise"], "EC-EXAMPLE")
                        self.assertEqual("PASS", impact["status"])
                        self.assertEqual({"VS-PURCHASE", "VS-CANCEL"},
                                         {s["stream"] for s in impact["affected_stages"]})
                        self.assertIn(render_entity_index_block(enterprise, "enterprise"),
                                      (ROOT / "enterprise/INDEX-GUIDE.md").read_text())
                        pending = [r for r in result["archive_rows"] if r["path"] == str(archive)
                                   and r["delta"] != "—"]
                        self.assertEqual(["[U] 待复核愿景"], [r["delta"] for r in pending])
                        self.assertIn("mission-and-vision.md#背景与愿景", pending[0]["subtitle"])
                except ValueError as exc:
                    if drift:
                        self.assertEqual("批准后原件变化", str(exc))
                        self.assertEqual({**before, archive: before[archive] + b"external edit\n"}, snapshot())
                    elif attempt == "fault" and str(exc) == "断链 EC-EXAMPLE":
                        self.assertEqual(before, snapshot())
                    else:
                        raise
                else:
                    self.assertEqual("retry", attempt)
                self.assertFalse(protected)

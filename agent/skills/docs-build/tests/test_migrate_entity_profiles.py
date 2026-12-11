"""Transactional Profile v2 migration contracts for the 32-entity meta repo."""
from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = TESTS_DIR.parent / "scripts"
for path in (str(SCRIPTS), str(REPO_ROOT / "agent/scripts/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

import migrate_entity_profiles as migration  # noqa: E402
from knowledge_validation.frontmatter import parse as parse_frontmatter_fields  # noqa: E402


TYPE_BY_HIERARCHY = {
    "API": "API Endpoint",
    "TBL": "Data Table",
    "CMP": "Component",
    "MW": "Middleware Binding",
    "BD": "Business Domain",
    "BSD-L1": "Business Subdomain",
    "BL": "Business Line",
    "CAP": "Business Capability",
    "VC": "Value Chain",
    "TPL": "Technical Platform",
    "SLN": "Solution",
    "BSD-L2": "Business Subdomain",
    "MDG": "Master Data Domain",
    "BP": "Business Process",
    "BSP": "Business Subprocess",
    "PD": "Product",
    "PL": "Product Line",
    "TS": "Technical Service",
    "SYS": "System",
    "APP": "Application",
    "MS": "Microservice",
    "BSD-L3": "Business Subdomain",
    "BC": "Bounded Context",
    "AGG": "Aggregate",
    "AB": "Ability",
    "DS": "Data Store",
    "ENT": "Entity",
    "PM": "Product Module",
    "FT": "Feature",
    "FR": "Functional Requirement",
    "UC": "Use Case",
    "BR": "Business Rule",
}

# Explicit, verified migration map. Do not derive this list by splitting IDs or paths.
ENTITY_MAP = (
    ("application", "knowledge/application/MS-EXAMPLE/API-EXAMPLE.md", "API-EXAMPLE", "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE", "API"),
    ("application", "knowledge/data/ENT-EXAMPLE/TBL-EXAMPLE.md", "TBL-EXAMPLE", "TBL-EXAMPLE", "TBL"),
    ("application", "knowledge/technical/MW-EXAMPLE/CMP-EXAMPLE.md", "CMP-EXAMPLE", "CMP-EXAMPLE", "CMP"),
    ("application", "knowledge/technical/MW-EXAMPLE/MW-EXAMPLE.md", "MW-EXAMPLE", "MW-EXAMPLE", "MW"),
    ("company", "knowledge/business/BD/BD-EXAMPLE/BD-EXAMPLE.md", "BD-EXAMPLE", "BD-EXAMPLE", "BD"),
    ("company", "knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE.md", "BSD-EXAMPLE", "BSD-EXAMPLE", "BSD-L1"),
    ("company", "knowledge/business/BL/BL-EXAMPLE.md", "BL-EXAMPLE", "BL-EXAMPLE", "BL"),
    ("company", "knowledge/business/VC-EXAMPLE/CAP/CAP-EXAMPLE.md", "CAP-EXAMPLE", "CAP-EXAMPLE", "CAP"),
    ("company", "knowledge/business/VC-EXAMPLE/VC-EXAMPLE.md", "VC-EXAMPLE", "VC-EXAMPLE", "VC"),
    ("company", "knowledge/technical/TPL/TPL-EXAMPLE.md", "TPL-EXAMPLE", "TPL-EXAMPLE", "TPL"),
    ("solution", "knowledge/application/SLN-EXAMPLE.md", "SLN-EXAMPLE", "SLN-EXAMPLE", "SLN"),
    ("solution", "knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md", "BSD-EXAMPLE-L2", "BSD-EXAMPLE-L2", "BSD-L2"),
    ("solution", "knowledge/data/MDG-EXAMPLE.md", "MDG-EXAMPLE", "MDG-EXAMPLE", "MDG"),
    ("solution", "knowledge/product/BP/BP-EXAMPLE.md", "BP-EXAMPLE", "BP-EXAMPLE", "BP"),
    ("solution", "knowledge/product/BP/BSP-EXAMPLE.md", "BSP-EXAMPLE", "BSP-EXAMPLE", "BSP"),
    ("solution", "knowledge/product/PL-EXAMPLE/PD-EXAMPLE.md", "PD-EXAMPLE", "PD-EXAMPLE", "PD"),
    ("solution", "knowledge/product/PL-EXAMPLE/PL-EXAMPLE.md", "PL-EXAMPLE", "PL-EXAMPLE", "PL"),
    ("solution", "knowledge/technical/TS/TS-EXAMPLE.md", "TS-EXAMPLE", "TS-EXAMPLE", "TS"),
    ("system", "knowledge/application/SYS-EXAMPLE/SYS-EXAMPLE.md", "SYS-EXAMPLE", "SYS-EXAMPLE", "SYS"),
    ("system", "knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md", "APP-EXAMPLE", "APP-EXAMPLE", "APP"),
    ("system", "knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md", "MS-EXAMPLE", "APP-EXAMPLE/MS-EXAMPLE", "MS"),
    ("system", "knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BSD-EXAMPLE-L3.md", "BSD-EXAMPLE-L3", "BSD-EXAMPLE-L3", "BSD-L3"),
    ("system", "knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/BC-EXAMPLE.md", "BC-EXAMPLE", "BC-EXAMPLE", "BC"),
    ("system", "knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AGG-EXAMPLE.md", "AGG-EXAMPLE", "AGG-EXAMPLE", "AGG"),
    ("system", "knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-EXAMPLE.md", "AB-EXAMPLE", "AB-EXAMPLE", "AB"),
    ("system", "knowledge/data/MDG-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md", "DS-EXAMPLE", "DS-EXAMPLE", "DS"),
    ("system", "knowledge/data/MDG-EXAMPLE/DS-EXAMPLE/ENT-EXAMPLE.md", "ENT-EXAMPLE", "ENT-EXAMPLE", "ENT"),
    ("system", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md", "PM-EXAMPLE", "PM-EXAMPLE", "PM"),
    ("system", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FT-EXAMPLE.md", "FT-EXAMPLE", "FT-EXAMPLE", "FT"),
    ("system", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/FR-EXAMPLE.md", "FR-EXAMPLE", "FR-EXAMPLE", "FR"),
    ("system", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/UC-EXAMPLE.md", "UC-EXAMPLE", "UC-EXAMPLE", "UC"),
    ("system", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/BR-EXAMPLE.md", "BR-EXAMPLE", "BR-EXAMPLE", "BR"),
)

RELATED = {
    "API-EXAMPLE": "MS-EXAMPLE",
    "TBL-EXAMPLE": "ENT-EXAMPLE",
    "CMP-EXAMPLE": "MW-EXAMPLE",
    "MW-EXAMPLE": "TS-EXAMPLE",
    "BD-EXAMPLE": "BD-EXAMPLE",
    "BSD-EXAMPLE": "BD-EXAMPLE",
    "CAP-EXAMPLE": "VC-EXAMPLE",
    "SLN-EXAMPLE": "PL-EXAMPLE",
    "BSD-EXAMPLE-L2": "BSD-EXAMPLE",
    "BP-EXAMPLE": "SLN-EXAMPLE",
    "BSP-EXAMPLE": "BP-EXAMPLE",
    "PD-EXAMPLE": "PL-EXAMPLE",
    "APP-EXAMPLE": "SYS-EXAMPLE",
    "MS-EXAMPLE": "APP-EXAMPLE",
    "BSD-EXAMPLE-L3": "BSD-EXAMPLE-L2",
    "BC-EXAMPLE": "BSD-EXAMPLE-L3",
    "AGG-EXAMPLE": "BC-EXAMPLE",
    "AB-EXAMPLE": "AGG-EXAMPLE",
    "DS-EXAMPLE": "MDG-EXAMPLE",
    "ENT-EXAMPLE": "DS-EXAMPLE",
    "PM-EXAMPLE": "PD-EXAMPLE",
    "FT-EXAMPLE": "PM-EXAMPLE",
    "FR-EXAMPLE": "FT-EXAMPLE",
    "UC-EXAMPLE": "FR-EXAMPLE",
    "BR-EXAMPLE": "FR-EXAMPLE",
}

HIERARCHY = {local: hierarchy for _, _, local, _, hierarchy in ENTITY_MAP}
EXPECTED = {local: full_id for _, _, local, full_id, _ in ENTITY_MAP}


BUSINESS_PREFIXES = {"VC", "BD", "CAP", "BL", "BS", "BC", "AGG", "AB", "BSD"}
PRODUCT_PREFIXES = {"PL", "PD", "BP", "BSP", "PM", "FT", "FR", "UC", "BR"}


def _perspective(hierarchy: str) -> str:
    prefix = hierarchy.split("-", 1)[0]
    if prefix in BUSINESS_PREFIXES:
        return "business"
    if prefix in PRODUCT_PREFIXES:
        return "product"
    if prefix in {"SLN", "SYS", "APP", "MS", "API"}:
        return "application"
    if prefix in {"MDG", "DS", "ENT", "TBL"}:
        return "data"
    return "technical"


def _legacy_text(local: str, hierarchy: str, layer: str) -> str:
    profile_hierarchy = "BSD" if hierarchy.startswith("BSD-L") else hierarchy
    level = f"level: {hierarchy[-1]}\n" if hierarchy.startswith("BSD-L") else ""
    relation_lines = []
    if local == "API-EXAMPLE":
        relation_lines.append("- implements_to: MS-EXAMPLE")
        relation_lines.append("- supports_to: FT-EXAMPLE")
    elif local == "APP-EXAMPLE":
        relation_lines.append("- implements_to: [SYS-EXAMPLE](../SYS-EXAMPLE.md)")
        relation_lines.append("- implemented_by: [MS-EXAMPLE](MS-EXAMPLE/MS-EXAMPLE.md)")
    elif local == "AGG-EXAMPLE":
        relation_lines.extend((
            "- implements_to: [BC-EXAMPLE](../BC-EXAMPLE.md)",
            "- implemented_by: [AB-EXAMPLE](AB-EXAMPLE.md)",
        ))
        cross_lines = ["- mapped_by: [MS-EXAMPLE](../../../../../application/SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md)"]
    else:
        parent = RELATED.get(local)
        if parent == local:
            relation_lines.append(f"- children: [{parent}]({parent}.md)")
        elif parent:
            relation_lines.append(f"- implements_to: [{parent}]({parent}.md)")
    relations = "\n".join(relation_lines) if relation_lines else "- (none)"
    cross = "\n".join(cross_lines) if 'cross_lines' in locals() else "- (none)"
    return (
        "---\n"
        f"type: {TYPE_BY_HIERARCHY[hierarchy]}\n"
        f"title: {local} 标题\n"
        f"description: {local} 已核实定义。\n"
        f"tags: [{_perspective(hierarchy)}, {profile_hierarchy}]\n"
        'timestamp: "2026-12-10T00:00:00+08:00"\n'
        f"id: {local}\n"
        f"perspective: {_perspective(hierarchy)}\n"
        f"hierarchy: {profile_hierarchy}\n"
        f"layer_scope: {layer}\n"
        f"{level}"
        "---\n"
        "<!-- markdownlint-disable-next-line MD025 -->\n"
        f"# {local} 标题\n\n"
        "## 关系\n\n"
        f"{relations}\n\n"
        "## 跨视角\n\n"
        f"{cross}\n\n"
        "## 详细说明\n\n"
        f"- 保留 {local} 关系文本。\n"
    )


class MigrationFixture:
    def __init__(self, root: Path):
        self.root = root
        self.write_repo()

    def write_repo(self):
        layers = ("company", "solution", "system", "application")
        for layer in layers:
            (self.root / layer / "knowledge").mkdir(parents=True, exist_ok=True)
            guide = self.root / layer / "INDEX-GUIDE.md"
            guide.write_text(
                "# Guide\n\n## 三、知识视角\n\n### 3.1 入口\n\n"
                "### 3.2 实体导航\n\n"
                "<!-- docs-build:entity-index:begin -->\n"
                "> 旧导航\n"
                "<!-- docs-build:entity-index:end -->\n\n"
                "### 3.3 维护边界\n\nKEEP\n",
                encoding="utf-8",
            )
        for layer, relative, local, _full_id, hierarchy in ENTITY_MAP:
            path = self.root / layer / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(_legacy_text(local, hierarchy, layer), encoding="utf-8")

    def snapshot(self) -> dict[str, bytes]:
        return {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in sorted(self.root.rglob("*"))
            if path.is_file() and not path.is_symlink()
        }

    def entity_path(self, local: str) -> Path:
        for layer, relative, name, _full_id, _hierarchy in ENTITY_MAP:
            if name == local:
                return self.root / layer / relative
        raise KeyError(local)


class MigrateEntityProfilesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.fixture = MigrationFixture(Path(self.temp.name).resolve())

    def plan(self):
        return migration.build_migration_plan(
            self.fixture.root,
            ("company", "solution", "system", "application"),
        )

    def test_arbitrary_full_id_segments_cannot_authorize_legacy_api_path(self):
        api_path = self.fixture.root / "application/knowledge/application/MS-Q/API-Q.md"
        legacy = migration.OntologyProfile(
            full_id="API-Q",
            type="API Endpoint",
            title="API Q",
            description="接口。",
            timestamp="2026-12-10T00:00:00+08:00",
            hierarchy="API",
            legacy=True,
            legacy_id="API-Q",
            perspective="application",
            layer_scope="application",
        )
        record = migration._EntityRecord(
            path=api_path,
            layer="application",
            text="",
            body="",
            profile=legacy,
            relation_targets={"implements_to": ("APP-B/MS-Q",)},
            concrete_hierarchy="API",
            host_full_id="APP-B/MS-Q",
            host_local_id="MS-Q",
        )
        forged = migration.OntologyProfile(
            full_id="APP-A/MS-Q/API-Q",
            type="API Endpoint",
            title="API Q",
            description="接口。",
            timestamp="2026-12-10T00:00:00+08:00",
            hierarchy="API",
        )
        self.assertIsNone(migration._verified_legacy_api_path(record, forged))
        verified = migration.OntologyProfile(
            full_id="APP-B/MS-Q/API-Q",
            type="API Endpoint",
            title="API Q",
            description="接口。",
            timestamp="2026-12-10T00:00:00+08:00",
            hierarchy="API",
        )
        self.assertEqual(
            Path("knowledge/application/MS-Q/API-Q.md"),
            migration._verified_legacy_api_path(record, verified),
        )

    def test_dry_run_changes_nothing(self):
        before = self.fixture.snapshot()
        plan = self.plan()
        result = migration.apply_migration(plan, write=False)
        after = self.fixture.snapshot()
        self.assertFalse(result.write)
        self.assertEqual(before, after)
        self.assertEqual(result.entity_count, 32)
        self.assertEqual(result.navigation_count, 4)

    def test_migration_rewrites_all_32_entities(self):
        plan = self.plan()
        result = migration.apply_migration(plan, write=True)
        self.assertTrue(result.write)
        entity_files = [self.fixture.root / layer / relative for layer, relative, *_ in ENTITY_MAP]
        self.assertEqual(sum(path.read_text(encoding="utf-8").startswith("---\nontology:\n") for path in entity_files), 32)
        for path in entity_files:
            text = path.read_text(encoding="utf-8")
            fields = parse_frontmatter_fields(text.split("---", 2)[1])
            self.assertNotIn("id", fields)
            self.assertNotIn("perspective", fields)
            self.assertNotIn("layer_scope", fields)
            self.assertNotIn("level", fields)
            self.assertIn("ontology", fields)

    def test_bsd_levels_become_concrete_hierarchies(self):
        migration.apply_migration(self.plan(), write=True)
        levels = {}
        for local in ("BSD-EXAMPLE", "BSD-EXAMPLE-L2", "BSD-EXAMPLE-L3"):
            fields = parse_frontmatter_fields(self.fixture.entity_path(local).read_text(encoding="utf-8").split("---", 2)[1])
            levels[local] = fields["ontology"]["hierarchy"]
        self.assertEqual(levels, {
            "BSD-EXAMPLE": "BSD-L1",
            "BSD-EXAMPLE-L2": "BSD-L2",
            "BSD-EXAMPLE-L3": "BSD-L3",
        })

    def test_api_uses_scoped_full_id(self):
        migration.apply_migration(self.plan(), write=True)
        api = parse_frontmatter_fields(self.fixture.entity_path("API-EXAMPLE").read_text(encoding="utf-8").split("---", 2)[1])
        ms = parse_frontmatter_fields(self.fixture.entity_path("MS-EXAMPLE").read_text(encoding="utf-8").split("---", 2)[1])
        self.assertEqual(api["ontology"]["full_id"], "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE")
        self.assertEqual(ms["ontology"]["full_id"], "APP-EXAMPLE/MS-EXAMPLE")

    def test_references_and_navigation_use_full_id(self):
        migration.apply_migration(self.plan(), write=True)
        api = self.fixture.entity_path("API-EXAMPLE").read_text(encoding="utf-8")
        app = self.fixture.entity_path("APP-EXAMPLE").read_text(encoding="utf-8")
        agg = self.fixture.entity_path("AGG-EXAMPLE").read_text(encoding="utf-8")
        self.assertIn("- implements_to: APP-EXAMPLE/MS-EXAMPLE", api)
        self.assertIn("- implemented_by: [APP-EXAMPLE/MS-EXAMPLE](MS-EXAMPLE/MS-EXAMPLE.md)", app)
        self.assertIn("[APP-EXAMPLE/MS-EXAMPLE](../../../../../application/SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md)", agg)
        for layer in ("company", "solution", "system", "application"):
            guide = (self.fixture.root / layer / "INDEX-GUIDE.md").read_text(encoding="utf-8")
            self.assertIn("<!-- docs-build:entity-index:begin -->", guide)
            self.assertIn("<!-- docs-build:entity-index:end -->", guide)
            self.assertIn("| full_id | 名称 |", guide)
            rows = [line for line in guide.splitlines() if line.startswith("| [")]
            self.assertEqual(rows, sorted(rows, key=lambda line: line.split("](", 1)[0]))
        system_guide = (self.fixture.root / "system/INDEX-GUIDE.md").read_text(encoding="utf-8")
        self.assertIn("[APP-EXAMPLE/MS-EXAMPLE]", system_guide)
        self.assertIn("[APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE]", (self.fixture.root / "application/INDEX-GUIDE.md").read_text(encoding="utf-8"))

    def test_failure_rolls_back_every_file(self):
        plan = self.plan()
        before = self.fixture.snapshot()
        real_replace = migration.os.replace
        count = 0

        def fail_during_commit(source, destination):
            nonlocal count
            count += 1
            if count == 5:
                raise OSError("injected replace failure")
            return real_replace(source, destination)

        with patch.object(migration.os, "replace", side_effect=fail_during_commit):
            with self.assertRaises(migration.MigrationError) as caught:
                migration.apply_migration(plan, write=True)
        self.assertTrue(caught.exception.rollback_complete)
        self.assertEqual(self.fixture.snapshot(), before)
        self.assertEqual(list(self.fixture.root.rglob("*.tmp")), [])

    def test_cli_dry_run_json_reports_complete_plan_without_writes(self):
        before = self.fixture.snapshot()
        output = StringIO()
        with redirect_stdout(output):
            code = migration.main([
                "--repo-root", str(self.fixture.root),
                "--layers", "company,solution,system,application",
                "--dry-run", "--json",
            ])
        self.assertEqual(code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["status"], "ok")
        self.assertFalse(payload["write"])
        self.assertEqual(payload["entity_rewrites"], 32)
        self.assertEqual(payload["reference_rewrites"], 3)
        self.assertEqual(payload["navigation_rewrites"], 4)
        self.assertEqual(payload["unresolved_identities"], [])
        self.assertEqual(len(payload["references"]), 3)
        self.assertEqual(payload["written"], [])
        self.assertEqual(self.fixture.snapshot(), before)


if __name__ == "__main__":
    unittest.main()

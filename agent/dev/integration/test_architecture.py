"""架构图审计。每条 ARCH 规则各有一棵干净夹具和一棵违规夹具。"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

TOOLING = Path(__file__).resolve().parents[1] / "tooling"
sys.path.insert(0, str(TOOLING))

from architecture import audit_graph  # noqa: E402


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _manifest(
    kind: str,
    name: str,
    dependencies: dict[str, str] | None = None,
    exports: dict[str, str] | None = None,
    include: list[str] | None = None,
    dev: list[str] | None = None,
    derived: list[tuple[str, str, str | None]] | None = None,
) -> str:
    lines = [
        f"kind: {kind}",
        f"name: {name}",
        "schema: 2", "contract: 1.0.0", 'version: "2026.1215.1"',
    ]
    if dependencies is not None:
        lines.append("dependencies:")
        for key, value in dependencies.items():
            lines.append(f'  "{key}": "{value}"')
    if exports is not None:
        lines.append("exports:")
        for key, value in exports.items():
            lines.append(f"  {key}: {value}")
    if include is not None or dev is not None:
        lines.append("distribution:")
        lines.append("  include:")
        for item in include or []:
            lines.append(f"    - {item}")
        lines.append("  dev:")
        for item in dev or []:
            lines.append(f"    - {item}")
    if derived is not None:
        lines.append("derived:")
        for artifact, source, fingerprint in derived:
            lines.append(f"    - artifact: {artifact}")
            lines.append(f"      source: {source}")
            if fingerprint is not None:
                lines.append(f'      fingerprint: "{fingerprint}"')
    return "\n".join(lines) + "\n"


class ArchitectureAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="arch-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def test_release_graph_includes_repository_rules(self):
        from dev.architecture.rules import REPOSITORY_RULES
        skipped = {}
        hits = audit_graph(Path(__file__).resolve().parents[2],
                           extra_rules=REPOSITORY_RULES, skipped=skipped)
        self.assertEqual(hits, [])
        self.assertFalse([path for path in skipped if path.endswith("manifest.yaml")])

    def test_historical_and_store_data_do_not_hide_live_dependencies(self):
        self.write("modules/app/manifest.yaml", _manifest("module", "app", dev=["tests"]))
        self.write("modules/lib/manifest.yaml", _manifest("module", "lib"))
        source = "modules/app/tests/test_migration.py"
        data = 'old = "agent/modules/lib/private.py"\nretired = ".agents/skills/old"\n'
        self.write(source, data)
        self.assertEqual(audit_graph(self.root), [])
        self.write(source, data + 'open("modules/lib/private.py")\n'
                   'open("skills/old/run.py")\nopen("dev/testing/regression.py")')
        self.assertEqual([(hit["rule"], hit["target"]) for hit in audit_graph(self.root)], [
            ("ARCH-01", "skills/old/run.py"),
            ("ARCH-03", "dev/testing/regression.py"),
            ("ARCH-05", "modules/lib/private.py"),
            ("ARCH-06", "modules/lib/manifest.yaml"),
        ])

    def test_arch01_module_may_depend_on_another_module(self):
        self.write(
            "modules/core/foundation/manifest.yaml",
            _manifest("module", "core/foundation", {"knowledge/instance": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "modules/knowledge/instance/manifest.yaml",
            _manifest("module", "knowledge/instance"),
        )
        self.assertEqual(audit_graph(self.root), [])

    def test_arch01_module_must_not_depend_on_skill(self):
        self.write(
            "modules/core/foundation/manifest.yaml",
            _manifest("module", "core/foundation", {"docs-build": "[1.0.0, 2.0.0)"}),
        )
        self.write("skills/docs-build/manifest.yaml", _manifest("skill", "docs-build"))
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-01",
                    "source": "modules/core/foundation/manifest.yaml",
                    "target": "skills/docs-build/manifest.yaml",
                }
            ],
        )

    def test_arch01_module_file_reference_to_skill_is_only_arch01(self):
        self.write("modules/core/foundation/manifest.yaml", _manifest("module", "core/foundation"))
        self.write(
            "skills/docs-build/manifest.yaml",
            _manifest("skill", "docs-build", exports={"api": "src/api.py"}),
        )
        self.write("modules/core/foundation/src/use.py", "see skills/docs-build/src/api.py\n")
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-01",
                    "source": "modules/core/foundation/src/use.py",
                    "target": "skills/docs-build/src/api.py",
                }
            ],
        )

    def test_arch02_skill_may_import_another_skills_export(self):
        self.write(
            "skills/alpha/manifest.yaml",
            _manifest("skill", "alpha", {"beta": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "skills/beta/manifest.yaml",
            _manifest("skill", "beta", exports={"public": "src/public.py"}),
        )
        self.write("skills/beta/src/public.py", "ok\n")
        self.write("skills/alpha/src/use.py", "see skills/beta/src/public.py\n")
        self.assertEqual(audit_graph(self.root), [])

    def test_arch02_skill_must_not_import_private_path(self):
        self.write(
            "skills/alpha/manifest.yaml",
            _manifest("skill", "alpha", {"beta": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "skills/beta/manifest.yaml",
            _manifest("skill", "beta", exports={"public": "src/public.py"}),
        )
        self.write("skills/alpha/src/use.py", "see skills/beta/src/private.py\n")
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-02",
                    "source": "skills/alpha/src/use.py",
                    "target": "skills/beta/src/private.py",
                }
            ],
        )

    def test_arch03_runtime_may_reference_module_export(self):
        self.write(
            "skills/alpha/manifest.yaml",
            _manifest("skill", "alpha", {"core/foundation": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "modules/core/foundation/manifest.yaml",
            _manifest("module", "core/foundation", exports={"api": "src/api.py"}),
        )
        self.write("skills/alpha/src/use.py", "see modules/core/foundation/src/api.py\n")
        self.assertEqual(audit_graph(self.root), [])

    def test_arch03_runtime_must_not_depend_on_dev(self):
        self.write("skills/alpha/manifest.yaml", _manifest("skill", "alpha"))
        self.write("skills/alpha/src/use.py", "see dev/tooling/architecture.py\n")
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-03",
                    "source": "skills/alpha/src/use.py",
                    "target": "dev/tooling/architecture.py",
                }
            ],
        )

    def test_arch04_manifest_graph_may_be_acyclic(self):
        self.write(
            "modules/core/a/manifest.yaml",
            _manifest("module", "core/a", {"core/b": "[1.0.0, 2.0.0)"}),
        )
        self.write("modules/core/b/manifest.yaml", _manifest("module", "core/b"))
        self.assertEqual(audit_graph(self.root), [])

    def test_arch04_manifest_cycle_is_a_violation(self):
        self.write(
            "modules/core/a/manifest.yaml",
            _manifest("module", "core/a", {"core/b": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "modules/core/b/manifest.yaml",
            _manifest("module", "core/b", {"core/a": "[1.0.0, 2.0.0)"}),
        )
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-04",
                    "source": "modules/core/a/manifest.yaml",
                    "target": "modules/core/b/manifest.yaml",
                },
                {
                    "rule": "ARCH-04",
                    "source": "modules/core/b/manifest.yaml",
                    "target": "modules/core/a/manifest.yaml",
                },
            ],
        )

    def test_arch04_shared_module_and_skill_do_not_share_cycle_edges(self):
        self.write(
            "modules/shared/manifest.yaml",
            _manifest("module", "shared", {"core/a": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "modules/core/a/manifest.yaml",
            _manifest("module", "core/a", {"shared": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "skills/shared/manifest.yaml",
            _manifest("skill", "shared", {"core/a": "[1.0.0, 2.0.0)"}),
        )
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-01",
                    "source": "modules/core/a/manifest.yaml",
                    "target": "skills/shared/manifest.yaml",
                },
                {
                    "rule": "ARCH-04",
                    "source": "modules/core/a/manifest.yaml",
                    "target": "modules/shared/manifest.yaml",
                },
                {
                    "rule": "ARCH-04",
                    "source": "modules/shared/manifest.yaml",
                    "target": "modules/core/a/manifest.yaml",
                },
            ],
        )

    def test_arch05_import_of_exported_path_is_allowed(self):
        self.write(
            "modules/core/app/manifest.yaml",
            _manifest("module", "core/app", {"core/lib": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest("module", "core/lib", exports={"api": "src/api.py"}),
        )
        self.write("modules/core/app/src/use.py", "see modules/core/lib/src/api.py\n")
        self.assertEqual(audit_graph(self.root), [])

    def test_arch05_import_of_unexported_path_is_a_violation(self):
        self.write(
            "modules/core/app/manifest.yaml",
            _manifest("module", "core/app", {"core/lib": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest("module", "core/lib", exports={"api": "src/api.py"}),
        )
        self.write("modules/core/app/src/use.py", "see modules/core/lib/src/hidden.py\n")
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-05",
                    "source": "modules/core/app/src/use.py",
                    "target": "modules/core/lib/src/hidden.py",
                }
            ],
        )

    def test_arch06_declared_dependency_covers_use(self):
        self.write(
            "modules/core/app/manifest.yaml",
            _manifest("module", "core/app", {"core/lib": "[1.0.0, 2.0.0)"}),
        )
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest("module", "core/lib", exports={"api": "src/api.py"}),
        )
        self.write("modules/core/app/src/use.py", "see modules/core/lib/src/api.py\n")
        self.assertEqual(audit_graph(self.root), [])

    def test_arch06_use_without_dependency_is_a_violation(self):
        self.write("modules/core/app/manifest.yaml", _manifest("module", "core/app"))
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest("module", "core/lib", exports={"api": "src/api.py"}),
        )
        self.write("modules/core/app/src/use.py", "see modules/core/lib/src/api.py\n")
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-06",
                    "source": "modules/core/app/src/use.py",
                    "target": "modules/core/lib/manifest.yaml",
                }
            ],
        )

    def test_arch07_missing_legacy_file_is_not_effective(self):
        self.write("legacy-paths.txt", "scripts/old.py\n")
        self.write("modules/core/app/manifest.yaml", _manifest("module", "core/app"))
        self.write("modules/core/app/src/use.py", "see scripts/old.py\n")
        self.assertEqual(audit_graph(self.root), [])

    def test_arch07_reference_to_live_legacy_path_is_a_violation(self):
        self.write("legacy-paths.txt", "scripts/old.py\n")
        self.write("scripts/old.py", "legacy\n")
        self.write("modules/core/app/manifest.yaml", _manifest("module", "core/app"))
        self.write("modules/core/app/src/use.py", "see scripts/old.py\n")
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-07",
                    "source": "modules/core/app/src/use.py",
                    "target": "scripts/old.py",
                }
            ],
        )

    def test_arch08_matching_source_fingerprint_passes(self):
        source = "source-v1\n"
        self.write("modules/core/lib/contracts/in.txt", source)
        self.write("modules/core/lib/generated/out.txt", "derived\n")
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest(
                "module",
                "core/lib",
                derived=[("generated/out.txt", "contracts/in.txt", _sha256(source))],
            ),
        )
        self.assertEqual(audit_graph(self.root), [])

    def test_arch08_stale_source_fingerprint_is_drift(self):
        self.write("modules/core/lib/contracts/in.txt", "source-v1\n")
        self.write("modules/core/lib/generated/out.txt", "derived\n")
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest(
                "module",
                "core/lib",
                derived=[("generated/out.txt", "contracts/in.txt", "0" * 64)],
            ),
        )
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-08",
                    "source": "modules/core/lib/generated/out.txt",
                    "target": "modules/core/lib/contracts/in.txt",
                }
            ],
        )

    def test_arch08_missing_source_without_fingerprint_is_drift(self):
        self.write("modules/core/lib/generated/out.txt", "derived\n")
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest(
                "module",
                "core/lib",
                derived=[("generated/out.txt", "contracts/missing.txt", None)],
            ),
        )
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-08",
                    "source": "modules/core/lib/generated/out.txt",
                    "target": "modules/core/lib/contracts/missing.txt",
                }
            ],
        )

    def test_contract_markdown_examples_are_not_import_findings(self):
        self.write(
            "modules/core/development/manifest.yaml",
            _manifest("module", "core/development"),
        )
        self.write("dev/tooling/architecture.py", "tool\n")
        self.write(
            "skills/docs-build/manifest.yaml",
            _manifest("skill", "docs-build", exports={"api": "src/api.py"}),
        )
        self.write("skills/docs-build/src/api.py", "ok\n")
        self.write(
            "modules/core/development/contracts/dependencies.md",
            "示例见 dev/tooling/architecture.py. 以及 skills/docs-build/src/api.py。\n",
        )
        self.assertEqual(audit_graph(self.root), [])

    def test_trailing_dot_is_not_part_of_the_path_token(self):
        self.write("skills/alpha/manifest.yaml", _manifest("skill", "alpha"))
        self.write("skills/alpha/src/use.py", "see dev/tooling/architecture.py.\n")
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-03",
                    "source": "skills/alpha/src/use.py",
                    "target": "dev/tooling/architecture.py",
                }
            ],
        )

    def test_arch09_declared_dev_resource_may_be_packaged(self):
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest("module", "core/lib", include=["src/", "tests/"], dev=["tests/"]),
        )
        self.assertEqual(audit_graph(self.root), [])

    def test_arch09_undeclared_dev_resource_is_a_violation(self):
        self.write(
            "modules/core/lib/manifest.yaml",
            _manifest("module", "core/lib", include=["src/", "tests/"], dev=[]),
        )
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-09",
                    "source": "modules/core/lib/manifest.yaml",
                    "target": "tests/",
                }
            ],
        )

    def test_arch10_distinct_identities_pass(self):
        self.write("modules/core/foundation/manifest.yaml", _manifest("module", "core/foundation"))
        self.write("skills/docs-build/manifest.yaml", _manifest("skill", "docs-build"))
        self.assertEqual(audit_graph(self.root), [])

    def test_arch10_duplicate_kind_and_name_is_a_violation(self):
        self.write("modules/core/foundation/manifest.yaml", _manifest("module", "core/foundation"))
        self.write("modules/extra/same/manifest.yaml", _manifest("module", "core/foundation"))
        self.assertEqual(
            audit_graph(self.root),
            [
                {
                    "rule": "ARCH-10",
                    "source": "modules/core/foundation/manifest.yaml",
                    "target": "modules/extra/same/manifest.yaml",
                }
            ],
        )


if __name__ == "__main__":
    unittest.main()

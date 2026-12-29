"""Schema 2 公开入口、历史转换与开发定版。"""
from datetime import date
from pathlib import Path
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import yaml

from modules.core.development import packaging as pkg


class FormatTests(unittest.TestCase):
    def test_release_and_contract_order(self):
        self.assertLess(pkg.release("2024.0229.9"), pkg.release("2024.0229.10"))
        self.assertLess(pkg.release("2026.1231.99"), pkg.release("2027.0101.1"))
        for bad in ("2026.0229.1", "2024.0431.1", "2024.0101.0", "2026.12.19.1", None):
            with self.assertRaises(ValueError):
                pkg.release(bad)
        for value, ok in (("1.2.2", False), ("1.2.3", True), ("1.10.0", True), ("2.0.0", False)):
            self.assertEqual(pkg.satisfies(value, "[1.2.3, 2.0.0)"), ok)
        for bad in ("[1.0, 2.0.0)", "[2.0.0,1.0.0)", "[1.0.0,1.0.0)", "[,2.0.0)", "*"):
            with self.assertRaises(ValueError):
                pkg.interval(bad)

    def test_independent_schema_gates(self):
        for kind, legacy in (("manifest", {"schema_version": 1}), ("lock", {"format": 1}),
                             ("lock", {}), ("environment", {"version": 1})):
            pkg.require_schema(kind, {"schema": 2, "packages": [{"version": "external"}]})
            for bad in (legacy, {}, {"schema": "2"}, {"schema": 2.0}, {"schema": 3}):
                original = bad.copy()
                with self.assertRaises(ValueError):
                    pkg.require_schema(kind, bad)
                self.assertEqual(original, bad)

    def test_manifest_checks_all_edges_and_exports(self):
        manifest = dict(schema=2, kind="module", name="a", version="2026.1228.1",
                        contract="1.0.0", dependencies={}, exports={"api": "src"},
                        distribution={"include": ["manifest.yaml", "src"]})
        self.assertEqual(pkg.validate_v2(manifest), ("module", "a"))
        for change in (dict(schema_version=1), dict(contract="1.0"), dict(exports={"api": "hidden"}),
                       dict(dev_dependencies={"b": "*"}), dict(dependencies={"c": ""}),
                       dict(capabilities={"run": {"d": "[1,2)"}})):
            with self.assertRaises(ValueError):
                pkg.validate_v2({**manifest, **change})


def legacy_package(root, name, files, exports, *, deps=(), features=None, version="2026.12.19.1"):
    folder = root / "modules" / name
    for entry, content in files.items():
        path = folder / entry
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    span = ">=2026.12.19.1,<2027.01.01.1"
    manifest = dict(schema_version=1, kind="module", name=name, version=version,
                    contract_version="1.0", exports=exports, dependencies=dict.fromkeys(deps, span),
                    optional_dependencies={k: dict.fromkeys(v, span) for k, v in (features or {}).items()},
                    distribution={"include": ["manifest.yaml", *files]})
    (folder / "manifest.yaml").write_text(yaml.safe_dump(manifest))
    return folder


def legacy_tree(root):
    # 固定 01 的盘点输入，切换后的工作区清单不参与历史迁移测试。
    archive = subprocess.check_output(
        ["git", "archive", "c548dc7f79934c8444b36c1dd90aa9b1a5cccc9d",
         "agent/modules", "agent/skills", "agent/DESIGN.md"],
        cwd=Path(__file__).resolve().parents[6])
    subprocess.run(["tar", "-xf", "-", "--strip-components=1", "-C", str(root)],
                   input=archive, check=True)


def legacy_module(root, name):
    """Resolve by identity inside the archived fixture, independent of live locations."""
    matches = [p.parent for p in (root / "modules").rglob("manifest.yaml")
               if pkg.parse_manifest(p.read_bytes())["name"] == name]
    assert len(matches) == 1, (name, matches)
    return matches[0]


def isolated_probe(root, consumer, *, omit=(), test=None, cases=()):
    """只复制运行闭包，用独立解释器执行，禁止回落到工作区 PYTHONPATH。"""
    with TemporaryDirectory() as tmp:
        installed = Path(tmp)
        pending = [consumer]
        copied = set()
        while pending:
            name = pending.pop()
            if name in copied or name in omit:
                continue
            copied.add(name)
            package = root / name
            data = pkg.parse_manifest((package / "manifest.yaml").read_bytes())
            pending.extend("modules/" + dep for dep in data.get("dependencies", {}))
            for entry in data["distribution"]["include"]:
                src, dst = package / entry, installed / name / entry
                dst.parent.mkdir(parents=True, exist_ok=True)
                if src.is_dir():
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, dst)
        if test:
            dest = installed / consumer / test
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / consumer / test, dest)
            return subprocess.run([sys.executable, "-I", "-B", str(dest), *cases], cwd=installed,
                                  env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"},
                                  capture_output=True, text=True)
        if consumer.startswith("skills/"):
            cli = pkg.load_v2(root / consumer)["exports"]["cli"]
            script = f"import runpy; runpy.run_path('{consumer}/{cli}')"
        else:
            script = "import " + consumer.replace("/", ".")
        return subprocess.run([sys.executable, "-I", "-B", "-c",
                               "import sys; sys.path.insert(0, sys.argv[1]); " + script, str(installed)],
                              cwd=installed, capture_output=True, text=True)


class ConversionTests(unittest.TestCase):
    def test_generate_requires_its_own_exported_call(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = "knowledge/ontology/engine"
            provider = legacy_package(root, engine, {"schema.py": "def other(): pass"}, {"schema": "schema.py"})
            script = "from modules.knowledge.ontology.engine.schema import generate_artifacts\n"
            cli = legacy_package(root, "knowledge/ontology/cli",
                                 {"scripts/generate.py": script + "def main(): generate_artifacts()"},
                                 {"scripts": "scripts/generate.py"}, features={"generate": [engine]})
            with self.assertRaisesRegex(ValueError, "generate_artifacts"):
                convert(root)
            (provider / "schema.py").write_text("def generate_artifacts(): pass")
            (cli / "scripts/generate.py").write_text(script + "def main(): pass  # generate_artifacts()")
            with self.assertRaisesRegex(ValueError, "generate_artifacts"):
                convert(root)
            (cli / "scripts/generate.py").write_text(script + "def main(): generate_artifacts()")
            self.assertEqual(convert(root)[0]["usage"]["symbol"], "generate_artifacts")

    def test_conversion_conflict_rolls_back_and_retries(self):
        from unittest.mock import patch
        from dev.tooling.convert_manifests import convert
        from modules.core.foundation.common import filesystem

        with TemporaryDirectory() as tmp:
            first, last = [legacy_package(Path(tmp), name, {"api.py": ""}, {"api": "api.py"})
                           / "manifest.yaml" for name in "ab"]
            original = first.read_bytes()
            external = b"# external\n" + last.read_bytes()
            replace = filesystem.replace

            def edit_last(*args):
                result = replace(*args)
                last.write_bytes(external)
                return result

            with patch.object(filesystem, "replace", edit_last):
                with self.assertRaises(filesystem.Conflict):
                    convert(tmp)
            self.assertEqual(last.read_bytes(), external)
            self.assertEqual(first.read_bytes(), original)
            convert(tmp)
            for path in (first, last):
                self.assertEqual(pkg.load_v2(path.parent)["schema"], 2)

    def test_preflight_rejects_late_conflict_without_replacing_first(self):
        from unittest.mock import patch
        from dev.tooling.convert_manifests import convert
        from modules.core.foundation.common import filesystem

        with TemporaryDirectory() as tmp:
            first, last = [legacy_package(Path(tmp), name, {"api.py": ""}, {"api": "api.py"})
                           / "manifest.yaml" for name in "ab"]
            initial = first.stat().st_ino, first.stat().st_mtime_ns
            read = filesystem.read_snapshot

            def edit_last(root, relative):
                result = read(root, relative)
                if root / relative == last.resolve():
                    last.write_bytes(b"# external\n" + result[1])
                return result

            with patch.object(filesystem, "read_snapshot", edit_last):
                with self.assertRaises(filesystem.Conflict):
                    convert(tmp)
            self.assertEqual(initial, (first.stat().st_ino, first.stat().st_mtime_ns))

    def test_required_snapshot_is_verified_without_history(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fs = "core/foundation/common/filesystem"
            provider = legacy_package(root, fs, {"api.py": ""}, {"api": "api.py"}, version="2026.12.19.2")
            source = "from modules.core.foundation.common import filesystem as fs\nfs.read_snapshot()"
            client = legacy_package(root, "client", {"api.py": source}, {"api": "api.py"}, deps=[fs])
            with self.assertRaisesRegex(ValueError, "read_snapshot"):
                convert(root)
            (provider / "api.py").write_text("def read_snapshot(): pass")
            convert(root)
            self.assertEqual(pkg.load_v2(client)["dependencies"][fs], "[1.1.0, 2.0.0)")

    def test_duplicate_legacy_key_stops_conversion(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "modules/a/manifest.yaml"
            path.parent.mkdir(parents=True)
            path.write_text("schema_version: 0\nschema_version: 1\nkind: module\nname: a\n"
                            "version: 2026.12.19.1\ncontract_version: '1.0'\n"
                            "exports: {api: api.py}\ndistribution: {include: [manifest.yaml, api.py]}\n")
            path.with_name("api.py").touch()
            before = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "duplicate"):
                pkg.load(path.parent)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                convert(tmp)
            self.assertEqual(path.read_bytes(), before)


@unittest.skipUnless(os.environ.get("DIST_02_HISTORY") == "1", "requires c548dc7f")
class HistoricalTests(unittest.TestCase):
    def test_build_evidence_requires_reviewed_dispatch(self):
        from dev.tooling.convert_manifests import convert

        for condition in ('if args.command in {"build", "validate"}:', 'if args.command == "build":'):
            with self.subTest(condition=condition), TemporaryDirectory() as tmp:
                root = Path(tmp)
                legacy_tree(root)
                command = legacy_module(root, "knowledge/ontology/cli") / "__init__.py"
                original = command.read_text()
                self.assertEqual(original.count(condition), 1)
                command.write_text(original.replace(condition, 'if args.command == "validate":'))
                before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in root.rglob("manifest.yaml")}
                with self.assertRaisesRegex(ValueError, "ontology dispatch"):
                    convert(root)
                self.assertEqual(before, {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in before})

    def test_optional_evidence_cannot_be_borrowed_from_another_capability(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_tree(root)
            before = {p: p.read_bytes() for p in root.rglob("manifest.yaml")}
            for target, token in (
                ("knowledge/ontology/cli/__init__.py", "pipeline.validate_direct"),
                ("knowledge/ontology/cli/__init__.py", "pipeline.build_database"),
                ("knowledge/ontology/storage/build.py", "build_asserted_store"),
                ("core/engineering/stacks/build-tools/maven/README.md", "maven-java.yaml"),
                ("core/engineering/stacks/build-tools/maven/README.md", "maven-spring.yaml"),
                ("core/engineering/stacks/middleware/dubbo/policy.md", "Spring 集成"),
            ):
                with self.subTest(token=token):
                    path = root / "modules" / target
                    original = path.read_text()
                    path.write_text(original.replace(token, "removed"))
                    try:
                        with self.assertRaises(ValueError):
                            convert(root)
                        self.assertEqual(before, {p: p.read_bytes() for p in before})
                    finally:
                        path.write_text(original)

    def test_joint_pruning_keeps_required_paths(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_tree(root)
            governance = "knowledge/authoring/authoring/governance"
            model = "knowledge/ontology/model"
            skills = {
                "sdx-test": ("sdx/shared", "sdx/testing", "TestPackageTests.test_missing_design_lists_blind_spots"),
                "sdx-architecture": ("sdx/decision", "sdx/architecture",
                                     "ArchitecturePackageTests.test_snapshot_and_single_service_requires_fsd"),
                "kn-extract": (governance, "knowledge/authoring/production/extract",
                               "KnExtractPackageTests.test_preview_consumes_overview_vocabulary_and_retains_unrelated"),
            }
            removed = {("skill", name): values[0] for name, values in skills.items()}
            removed["module", "knowledge/instance/document"] = "core/foundation/common/markdown"
            removed["module", "knowledge/authoring/maintenance/tag"] = governance
            for suffix in ("maintenance/merge", "maintenance/revise", "production/archive",
                           "production/distill", "production/extract"):
                removed["module", "knowledge/authoring/" + suffix] = model
            original = {p.parent: set(pkg.parse_manifest(p.read_bytes()).get("dependencies", {}))
                        for p in root.rglob("manifest.yaml")}
            convert(root)
            candidates = {}
            for folder, deps in original.items():
                data = pkg.load_v2(folder)
                key = data["kind"], data["name"]
                if key in removed:
                    deps.remove(removed[key])
                    candidates[key] = folder.relative_to(root).as_posix()
                self.assertEqual(set(data.get("dependencies", {})), deps, folder)
            self.assertEqual(candidates.keys(), removed.keys())
            for (kind, name), owner in candidates.items():
                with self.subTest(owner=owner):
                    probe = isolated_probe(root, owner)
                    self.assertEqual(probe.returncode, 0, probe.stderr)
                    if kind == "module":
                        test = f"tests/test_{Path(name).name}_api.py"
                        probe = isolated_probe(root, owner, test=test)
                        self.assertEqual(probe.returncode, 0, probe.stderr)
                        self.assertIn("Ran ", probe.stderr)
            for name, (_, required, case) in skills.items():
                owner = candidates["skill", name]
                probe = isolated_probe(root, owner, test="tests/test_skill_package.py", cases=[case])
                self.assertEqual(probe.returncode, 0, probe.stderr)
                self.assertIn("Ran 1 test", probe.stderr)
                probe = isolated_probe(root, owner, omit={"modules/" + required})
                self.assertNotEqual(probe.returncode, 0)
                self.assertIn(required.split("/")[-1], probe.stderr)

    def test_changed_consumers_are_not_pruned(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_tree(root)
            skill = next(p.parent for p in root.rglob("manifest.yaml")
                         if pkg.parse_manifest(p.read_bytes())["name"] == "sdx-test")
            path = skill / "manifest.yaml"
            path.write_text(path.read_text().replace("2026.12.27.1", "2026.12.27.2"))
            tag = legacy_module(root, "knowledge/authoring/maintenance/tag")
            with (tag / "core.py").open("a") as stream:
                stream.write("\nfrom modules.knowledge.authoring.authoring import governance\n")
            convert(root)
            self.assertIn("sdx/shared", pkg.load_v2(skill)["dependencies"])
            self.assertIn("knowledge/authoring/authoring/governance", pkg.load_v2(tag)["dependencies"])

    def test_tag_works_without_direct_governance(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_tree(root)
            tag = legacy_module(root, "knowledge/authoring/maintenance/tag").relative_to(root).as_posix()
            governance = "knowledge/authoring/authoring/governance"
            probe = isolated_probe(root, tag, omit={"modules/" + governance},
                                   test="tests/test_tag_api.py")
            self.assertEqual(probe.returncode, 0, probe.stderr)
            self.assertIn("Ran 5 tests", probe.stderr)
            # 原盘点的 Overview 无依赖。另造一条传递路径，保证转换只移除 Tag 直连。
            overview = legacy_module(root, "knowledge/authoring/authoring/overview")
            manifest = overview / "manifest.yaml"
            manifest.write_text(manifest.read_text() +
                                f'\ndependencies:\n  {governance}: ">=2026.12.19.1,<2027.01.01.1"\n')
            convert(root)
            self.assertIn("knowledge/authoring/authoring/overview", pkg.load_v2(root / tag)["dependencies"])
            self.assertIn(governance, pkg.load_v2(overview)["dependencies"])
            self.assertNotIn(governance, pkg.load_v2(root / tag)["dependencies"])
            self.assertIn(governance, pkg.load_v2(root / tag / "../merge")["dependencies"])
            self.assertIn("knowledge/ontology/model", pkg.load_v2(root / "modules" / governance)["dependencies"])

    def test_active_inventory_in_isolation(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_tree(root)
            files = list(root.rglob("manifest.yaml"))
            self.assertEqual(len(files), 106)
            evidence = convert(root)
            self.assertEqual(len(evidence), 185)
            self.assertEqual(sum(e["group"].startswith("capabilities.") for e in evidence), 7)
            for edge in evidence:
                self.assertTrue((root / edge["usage"]["file"]).is_file())
                self.assertTrue(pkg.satisfies(edge["baseline"]["contract"], edge["interval"]))
                self.assertTrue(pkg.matches(edge["baseline"]["release"], edge["legacy"]))
            optional = {(e["group"].split(".")[1], e["provider"].split("/")[-1]): e["usage"]
                        for e in evidence if e["group"].startswith("capabilities.")}
            for feature, provider, symbol in (("generate", "engine", "generate_artifacts"),
                                              ("build", "engine", "build_database"),
                                              ("validate", "engine", "validate_direct"),
                                              ("build", "storage", "build_asserted_store")):
                usage = optional[feature, provider]
                self.assertEqual(usage["symbol"], symbol)
                self.assertIn(symbol, (root / usage["file"]).read_text().splitlines()[usage["line"] - 1])
            for feature, provider, rule in (("java-build", "java", "release"),
                                            ("spring-build", "spring", "java_minimum"),
                                            ("spring-integration", "spring", "api_namespace")):
                usage = optional[feature, provider]
                self.assertEqual(usage["kind"], "policy")
                self.assertEqual(usage["rule"], rule)
                self.assertIn(provider, usage["text"].lower())
            reviewed = {e["consumer"][1]: e for e in evidence if "basis" in e["usage"]}
            for owner, contract in (("sdx-decision", "领域与 ADR 独立编号"),
                                    ("sdx-domain-division", "领域与 ADR 独立编号"),
                                    ("sdx-solution", "`SOLUTION`")):
                usage = reviewed[owner]["usage"]
                self.assertEqual(usage["kind"], "text-contract")
                self.assertIn(contract, [ref["text"] for ref in usage["basis"]])
            self.assertEqual(len(reviewed), 5)
            self.assertFalse([e for e in evidence if e["usage"]["kind"] in ("declared", "conflict")])
            for name, edge in reviewed.items():
                with self.subTest(consumer=name):
                    usage = edge["usage"]
                    for ref in [usage, *usage["basis"]]:
                        line = (root / ref["file"]).read_text().splitlines()[ref["line"] - 1]
                        self.assertIn(ref["text"], line)
                    consumer = edge["consumer"][0] + "s/" + name
                    full = isolated_probe(root, consumer)
                    self.assertEqual(full.returncode, 0, full.stderr)
                    missing = isolated_probe(root, consumer, omit={"modules/" + edge["provider"]})
                    if name in {"kn-build", "sdx-fsd"}:
                        self.assertIn(edge["provider"].split("/")[-1], missing.stderr)
                        self.assertNotEqual(missing.returncode, 0)
                        self.assertEqual(usage["kind"], "transitive")
                    else:
                        self.assertEqual(missing.returncode, 0, missing.stderr)
                        self.assertIn("未核实", usage["status"])
                        self.assertIn("未核实", edge["baseline"]["status"])
            with self.assertRaises(ValueError):
                convert(root)

    def test_snapshot_calls_override_an_understated_date(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_tree(root)
            files = list(root.rglob("manifest.yaml"))
            fs = "core/foundation/common/filesystem"
            config = legacy_module(root, "core/foundation/agent/config") / "manifest.yaml"
            config.write_text(config.read_text().replace(">=2026.12.19.2", ">=2026.12.19.1"))
            dev = legacy_module(root, "core/foundation/agent/resources") / "manifest.yaml"
            dev.write_text(dev.read_text() + f'\ndev_dependencies:\n  {fs}: ">=2026.12.19.2,<2027.01.01.1"\n')
            evidence = convert(root)
            self.assertEqual(len(evidence), 178 + 7 + 1)
            calls = {edge["consumer"][1]: edge["usage"] for edge in evidence
                     if edge["provider"] == fs and edge["group"] == "dependencies"}
            self.assertEqual(len(calls), 4)
            for owner, usage in calls.items():
                self.assertEqual(usage["symbol"], "snapshot" if owner.endswith(("resources", "workspace"))
                                 else "read_snapshot")
                self.assertIn(usage["symbol"], (root / usage["file"]).read_text().splitlines()[usage["line"] - 1])
            packages = {m["name"]: m for m in (pkg.load_v2(p.parent) for p in files)}
            self.assertEqual(packages[fs]["contract"], "1.1.0")
            for owner in ("core/foundation/agent/config", "knowledge/instance/document"):
                self.assertEqual(packages[owner]["dependencies"][fs], "[1.1.0, 2.0.0)")
            resources = packages["core/foundation/agent/resources"]
            self.assertEqual(resources["dependencies"][fs], "[1.0.0, 2.0.0)")
            self.assertEqual(resources["dev_dependencies"][fs], "[1.1.0, 2.0.0)")
            self.assertEqual(packages["grilling"]["contract"], "3.0.0")
            self.assertEqual(set(packages["knowledge/ontology/cli"]["capabilities"]),
                             {"generate", "validate", "build"})
            with self.assertRaises(ValueError):
                convert(root)

    def test_provider_without_required_symbol_is_rejected_before_any_write(self):
        from dev.tooling.convert_manifests import convert

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy_tree(root)
            api = legacy_module(root, "core/foundation/common/filesystem") / "__init__.py"
            api.write_text(api.read_text().replace("def read_snapshot(", "def removed("))
            before = {p: p.read_bytes() for p in root.rglob("manifest.yaml")}
            with self.assertRaisesRegex(ValueError, "read_snapshot"):
                convert(root)
            self.assertEqual(before, {p: p.read_bytes() for p in before})

class FinalizeTests(unittest.TestCase):
    def setUp(self):
        from dev.tooling import finalize_packages
        self.tool = finalize_packages
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "before"
        self.work = Path(tmp.name) / "after"
        for name in ("a", "b"):
            root = self.base / "modules" / name
            root.mkdir(parents=True)
            (root / "api.py").write_text("def read(): pass\n")
            (root / "tests").mkdir()
            data = dict(schema=2, kind="module", name=name, version="2026.1228.9",
                        contract="1.2.3", exports={"api": "api.py"},
                        dependencies={"b": "[1.2.3, 2.0.0)"} if name == "a" else {},
                        distribution={"include": ["manifest.yaml", "api.py"], "dev": ["tests"]})
            (root / "manifest.yaml").write_text(yaml.safe_dump(data))
        shutil.copytree(self.base, self.work)
        self.root = self.work / "modules/b"

    def test_external_edit_during_first_replace_survives(self):
        from unittest.mock import patch
        from modules.core.foundation.common import filesystem

        for name in ("a", "b"):
            (self.work / "modules" / name / "api.py").write_text("def read(): return 3")
        second = self.root / "manifest.yaml"
        first = self.work / "modules/a/manifest.yaml"
        original = first.read_bytes()
        external = b"# external\n" + second.read_bytes()
        replace = filesystem.replace

        def concurrent_edit(*args):
            result = replace(*args)
            second.write_bytes(external)
            return result

        with patch.object(filesystem, "replace", concurrent_edit):
            with self.assertRaises(filesystem.Conflict):
                self.tool.finalize(self.base, self.work, date(2027, 1, 1), {})
        self.assertEqual(second.read_bytes(), external)
        self.assertEqual(first.read_bytes(), original)
        self.assertEqual(len(self.tool.finalize(self.base, self.work, date(2027, 1, 1), {})), 2)

    def test_rollback_skips_external_edit_and_restores_other_writes(self):
        from unittest.mock import patch
        from modules.core.foundation.common import filesystem

        for tree in (self.base, self.work):
            third = tree / "modules/c"
            shutil.copytree(tree / "modules/b", third)
            manifest = third / "manifest.yaml"
            manifest.write_text(manifest.read_text().replace("name: b", "name: c"))
        paths = sorted(self.work.rglob("manifest.yaml"))
        for path in paths:
            path.with_name("api.py").write_text("def read(): return 3")
        original = [path.read_bytes() for path in paths]
        replace = filesystem.replace

        def fail_on_third(root, relative, stamp, payload):
            if root / relative == paths[2].resolve():
                paths[1].write_bytes(b"# external\n" + original[1])
                raise OSError("injected failure")
            return replace(root, relative, stamp, payload)

        with patch.object(filesystem, "replace", fail_on_third):
            with self.assertRaises(filesystem.Conflict):
                self.tool.finalize(self.base, self.work, date(2027, 1, 1), {})
        self.assertEqual(paths[1].read_bytes(), b"# external\n" + original[1])
        self.assertEqual(paths[0].read_bytes(), original[0])
        self.assertEqual(paths[2].read_bytes(), original[2])
        self.assertEqual(len(self.tool.finalize(self.base, self.work, date(2027, 1, 1), {})), 3)

    def test_tightening_signature_requires_approval(self):
        (self.root / "api.py").write_text("def read(required): pass")
        args = self.base, self.work, date(2027, 1, 1), {}
        with self.assertRaisesRegex(ValueError, "read.*消费者.*a.*迁移.*回退"):
            self.tool.finalize(*args)
        self.tool.finalize(*args, approved={("module", "b")})
        self.assertEqual(pkg.load_v2(self.root)["contract"], "2.0.0")

    def test_optional_parameter_is_compatible_until_required(self):
        api = self.root / "api.py"
        api.write_text("def read(*, limit=None): pass")
        args = self.base, self.work, date(2027, 1, 1), {}
        self.tool.finalize(*args)
        self.assertEqual(pkg.load_v2(self.root)["contract"], "1.3.0")
        (self.base / "modules/b/api.py").write_text(api.read_text())
        api.write_text("def read(*, limit): pass")
        with self.assertRaisesRegex(ValueError, "迁移.*回退"):
            self.tool.finalize(*args)

    def test_binding_and_reexports_require_approval(self):
        architecture = Path(__file__).resolve().parents[4] / "sdx/architecture/__init__.py"
        real = architecture.read_text()
        method = "class Store:\n    @classmethod\n    def read(cls): pass"
        alias = "from .labels import derive_labels as labels\n"
        for old, new, symbol in (
            (method, method.replace("@classmethod", "@staticmethod"), "Store.read"),
            (method, method.replace("@classmethod", ""), "Store.read"),
            (alias, "", "labels"),
            ("from package.labels import derive_labels", "", "derive_labels"),
            (real, real.replace("from .labels import derive_labels", ""), "derive_labels"),
            (real, real.replace('    "derive_labels",', ""), "derive_labels"),
        ):
            with self.subTest(symbol=symbol):
                (self.base / "modules/b/api.py").write_text(old)
                (self.root / "api.py").write_text(new)
                with self.assertRaisesRegex(ValueError, symbol + ".*消费者.*a.*迁移.*回退"):
                    self.tool.finalize(self.base, self.work, date(2027, 1, 1), {})

    def test_installation_preview_reexport_tracks_definition(self):
        installation = Path(__file__).resolve().parents[4] / "platform/distribution/installation"
        original = (installation / "managed.py").read_text()
        for root in (self.base / "modules/b", self.root):
            shutil.copyfile(installation / "__init__.py", root / "api.py")
            (root / "managed.py").write_text(original)
            manifest = root / "manifest.yaml"
            data = yaml.safe_load(manifest.read_text())
            data["distribution"]["include"].append("managed.py")
            manifest.write_text(yaml.safe_dump(data))
        before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.work.rglob("manifest.yaml")}
        for replacement in ("def renamed(", "def preview(required, "):
            with self.subTest(replacement=replacement):
                self.assertIn("def preview(", original)
                (self.root / "managed.py").write_text(original.replace("def preview(", replacement))
                with self.assertRaisesRegex(ValueError, "preview.*消费者.*a.*迁移.*回退"):
                    self.tool.finalize(self.base, self.work, date(2027, 1, 1), {})
                self.assertEqual(before, {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in before})

    def test_removed_public_method_requires_approval(self):
        (self.base / "modules/b/api.py").write_text("class Store:\n    def read(self): pass")
        (self.root / "api.py").write_text("class Store: pass")
        with self.assertRaisesRegex(ValueError, "Store.read.*消费者.*a.*迁移.*回退"):
            self.tool.finalize(self.base, self.work, date(2027, 1, 1), {})

    def test_interval_spacing_is_not_a_release(self):
        manifest = self.work / "modules/a/manifest.yaml"
        manifest.write_text(manifest.read_text().replace(", 2.0.0)", ",2.0.0)"))
        self.assertEqual(self.tool.finalize(self.base, self.work, date(2027, 1, 1), {}), [])

    def test_effective_content(self):
        digest = self.tool.digest
        initial = digest(self.root)
        path = self.root / "manifest.yaml"
        path.write_text("# comment\n" + path.read_text().replace("1228.9", "1228.10"))
        (self.root / "tests/example").touch()
        self.assertEqual(digest(self.root), initial)
        (self.root / "api.py").chmod(0o755)
        self.assertNotEqual(digest(self.root), initial)

    def test_duplicate_schema_is_not_a_valid_manifest(self):
        path = self.root / "manifest.yaml"
        path.write_text("schema: 1\n" + path.read_text())
        with self.assertRaises(ValueError):
            pkg.load_v2(self.root)

    def test_internal_and_patch(self):
        (self.root / "api.py").write_text("def read(): return 2\n")
        for level, expected in (("internal", "1.2.3"), ("patch", "1.2.4")):
            self.tool.finalize(self.base, self.work, date(2026, 12, 29),
                               {("module", "b"): [level]})
            self.assertEqual(pkg.load_v2(self.root)["version"], "2026.1229.1")
            self.assertEqual(pkg.load_v2(self.root)["contract"], expected)

    def test_complete_once_per_task(self):
        api = self.root / "api.py"
        api.write_text("def read(): return 1\n")
        api.write_text(api.read_text() + "def write(): pass\n")
        for _ in range(2):
            self.tool.finalize(self.base, self.work, date(2026, 12, 28),
                               {("module", "b"): ["patch", "minor"]})
            self.assertEqual(pkg.load_v2(self.root)["version"], "2026.1228.10")
            self.assertEqual(pkg.load_v2(self.root)["contract"], "1.3.0")
            self.assertEqual(pkg.load_v2(self.work / "modules/a")["version"], "2026.1228.9")

    def test_removed_public_symbol_requires_approval(self):
        (self.root / "api.py").write_text("def renamed(): pass\n")
        args = self.base, self.work, date(2027, 1, 1), {}
        with self.assertRaisesRegex(ValueError, "module.*a.*迁移.*回退"):
            self.tool.finalize(*args)
        self.assertEqual(pkg.load_v2(self.root)["version"], "2026.1228.9")
        self.tool.finalize(*args, approved={("module", "b")})
        self.assertEqual(pkg.load_v2(self.root)["version"], "2027.0101.1")
        self.assertEqual(pkg.load_v2(self.root)["contract"], "2.0.0")

"""Independent I05 expectations for the two SDD distributions."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import subprocess
from shutil import copytree
import unittest

from modules.platform.distribution.installation import Install, read
from dev.testing import sdd_compatibility as audit


ROOT = Path(__file__).resolve().parents[3]
COMMON = "core/foundation/common/"


class CompatibilityTests(unittest.TestCase):
    def test_legacy_alone_cannot_pass_as_combination(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / "agent/skills/sdd/manifest.yaml"
            manifest.parent.mkdir(parents=True)
            manifest.write_text("dependencies:\n  core/foundation/common/markdown: '[1.0.0, 2.0.0)'\n")
            with self.assertRaisesRegex(ValueError, "SDD_I05_CANDIDATE"):
                audit.candidate_source(root, None)
            with self.assertRaisesRegex(ValueError, "legacy"):
                audit.candidate_source(root, str(root))
            # A damaged candidate must still go through candidate validation.
            manifest.write_text("dependencies: {}")
            self.assertEqual(audit.candidate_source(root, None), root)

    @classmethod
    def setUpClass(cls):
        override = os.environ.get("SDD_I05_LEGACY")
        if override:
            cls.legacy = Path(override).resolve()
        elif audit.is_legacy(ROOT):
            cls.legacy = ROOT
        else:
            sample = TemporaryDirectory()
            cls.addClassCleanup(sample.cleanup)
            cls.legacy = Path(sample.name).resolve()
            repository = subprocess.check_output(
                ["git", "rev-parse", "--show-toplevel"], cwd=ROOT, text=True
            ).strip()
            archive = subprocess.check_output([
                "git", "archive", "3d41e3f94b329d9a6876243f586ac376926832e5",
                "agent/skills/sdd", "agent/modules/core/foundation/common/markdown",
            ], cwd=repository)
            subprocess.run(["tar", "-xf", "-"], input=archive, cwd=cls.legacy, check=True)
        if not audit.is_legacy(cls.legacy):
            raise ValueError("expected legacy SDD_I05_LEGACY manifest")

    def test_historical_lock_only_allows_original_closure(self):
        with TemporaryDirectory() as tmp:
            plan = Install(Path(tmp), meta=self.legacy, packages=("sdd",)).preview()
            lock = plan["lock"]
            original = deepcopy(lock)
            self.assertEqual(set(audit.closure(lock, "legacy")), {"sdd", COMMON + "markdown"})
            self.assertEqual(lock, original)
            with self.assertRaisesRegex(ValueError, "runtime"):
                audit.closure(lock, "candidate")

    def test_framework_declarations_require_trigger_body_and_behavior(self):
        import json

        with TemporaryDirectory() as tmp:
            skill = Path(tmp)
            pages = skill / "references/frameworks"
            pages.mkdir(parents=True)
            (skill / "evals").mkdir()
            cases = []
            for key, name, method in (("tospec", "ToSpec", "to-spec"),
                                      ("speckit", "Spec Kit", "constitution"),
                                      ("openspec", "OpenSpec", "delta specs")):
                (pages / f"{key}.md").write_text(f"---\nid: {key}\nname: {name}\n---\n{method}")
                cases.append(dict(framework=key, method=method, prompt=key,
                                  missing="暂停", expected="保留原件"))
            (pages / "custom.md").write_text("custom 已停用，请重新选择")
            entry = skill / "SKILL.md"
            entry.write_text("---\ndescription: ToSpec、Spec Kit、OpenSpec\n---\n")
            evaluations = skill / "evals/frameworks.json"
            evaluations.write_text(json.dumps(dict(evals=cases)))
            audit.adapters(skill, skill)
            for path, replacement, reason in (
                (entry, "---\ndescription: ToSpec、Spec Kit\n---\nOpenSpec", "openspec"),
                (evaluations, json.dumps(dict(evals=cases[:-1])), "openspec"),
                (pages / "openspec.md", "---\nid: [\n---", "openspec"),
                (pages / "openspec.md", "---\nid: tospec\nname: ToSpec\n---", "openspec"),
                (pages / "openspec.md", "---\nid: openspec\nname: OpenSpec\n---", "openspec"),
            ):
                original = path.read_bytes()
                path.write_text(replacement)
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, reason):
                    audit.adapters(skill, skill)
                path.write_bytes(original)

    def test_legacy_distribution_replay(self):
        self.check_install(self.legacy, "legacy")

    def test_isolated_distribution_replay(self):
        source = audit.candidate_source(ROOT, os.environ.get("SDD_I05_CANDIDATE"))
        self.check_install(source, "candidate", upgrade=True)
        self.check_combination(source)

    def check_install(self, source, generation, *, upgrade=False):
        with TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            store = home / ".agents"
            native = store / "skills/implement/SKILL.md"
            native.parent.mkdir(parents=True)
            native.write_text("unmanaged")
            if upgrade:
                prior = Install(home, meta=self.legacy, packages=("sdd",))
                original = prior.preview()
                prior.apply(original["approval"], gate=lambda _: "isolated")
                audit.distribution(self.legacy / "agent", original["lock"], "legacy", store=store)
            install = Install(home, meta=source, packages=("sdd",))
            plan = install.preview()
            lock = plan["lock"]
            audit.distribution(source / "agent", lock, generation)
            install.apply(plan["approval"], gate=lambda _: "isolated")
            self.assertEqual(read(home)["lock"], lock)
            evidence = audit.distribution(source / "agent", lock, generation, store=store)
            self.assertEqual(evidence["generation"], generation)
            self.assertEqual(set(audit.release(source, store, lock, generation)),
                             set(evidence["versions"]))
            calls = audit.probe(store, generation)
            self.assertIn("markdown", calls)
            if generation == "candidate":
                self.assertEqual(set(calls), {"markdown", "git", "runtime", "filesystem", "yaml"})
                for fault in ("missing", "5.4", "7.0"):
                    self.assertIn("PyYAML", audit.probe(store, generation, fault=fault))
                self.assertEqual(read(home)["lock"], lock)
                missing = deepcopy(lock)
                missing["packages"] = [p for p in missing["packages"]
                                       if p["name"] != COMMON + "runtime"]
                with self.assertRaisesRegex(ValueError, "runtime"):
                    audit.closure(missing, generation)
                weak = deepcopy(lock)
                skill = next(p for p in weak["packages"] if p["name"] == "sdd")
                skill["dependencies"][COMMON + "markdown"] = "[1.0.0, 2.0.0)"
                with self.assertRaisesRegex(ValueError, "markdown"):
                    audit.closure(weak, generation)
                self.check_damage(store, source)
                damaged = home / "no-spans"
                copytree(store, damaged)
                module = damaged / "modules" / COMMON / "markdown/__init__.py"
                module.write_text(module.read_text() + "\ndel markdown_spans\n")
                with self.assertRaisesRegex(ValueError, "markdown_spans"):
                    audit.probe(damaged, generation)
            self.assertEqual(native.read_text(), "unmanaged")
            for fault, reason in (("extra", "extra"), ("version", "version"),
                                  ("dependencies", "dependencies")):
                broken = deepcopy(lock)
                if fault == "extra":
                    broken["packages"].append({"name": "extra"})
                else:
                    sdd = next(p for p in broken["packages"] if p["name"] == "sdd")
                    sdd[fault] = {} if fault == "dependencies" else "2099.0101.1"
                with self.assertRaisesRegex(ValueError, reason):
                    audit.closure(broken, generation)
            api = store / "modules" / COMMON / "markdown/__init__.py"
            api.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "markdown"):
                audit.distribution(source / "agent", lock, generation, store=store)

    def check_combination(self, source):
        with TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            for roots in (("sdd",), ("sdd", COMMON + "git")):
                install = Install(home, meta=source, packages=roots)
                plan = install.preview()
                install.apply(plan["approval"], gate=lambda _: "isolated")
                lock = read(home)["lock"]
                self.assertEqual({r["name"] for r in lock["roots"]}, set(roots))
                audit.distribution(source / "agent", lock, "candidate", store=home / ".agents")

    def check_damage(self, store, source):
        alias = store.parent / "alias"
        copytree(store, alias)
        pages = alias / "skills/sdd/references/frameworks"
        original = pages / "openspec.md"
        duplicate = pages / "OPENSPEC.md"
        if duplicate.exists():
            original.rename(duplicate)
        else:
            duplicate.write_bytes(original.read_bytes())
        with self.assertRaisesRegex(ValueError, "OPENSPEC"):
            audit.adapters(alias / "skills/sdd", source / "agent/skills/sdd")
        self.assertIn("OPENSPEC.md", audit.probe(alias, "candidate", fault="adapter"))

        for index, header in enumerate(("id: [", "id: tospec", "id: demo\nid: openspec")):
            damaged = store.parent / f"copy-{index}"
            copytree(store, damaged)
            skill = damaged / "skills/sdd"
            page = skill / "references/frameworks/openspec.md"
            page.write_text(f"---\n{header}\nname: OpenSpec\n---\ndelta specs")
            with self.subTest(header=header):
                release = store.parent / f"release-{index}"
                copytree(source / "agent/skills/sdd", release)
                (release / "references/frameworks/openspec.md").write_bytes(page.read_bytes())
                for target in (release, skill):
                    with self.assertRaisesRegex(ValueError, "openspec"):
                        audit.adapters(target, release)
                self.assertEqual(audit.probe(damaged, "candidate", fault="adapter"),
                                 ["openspec.md"])

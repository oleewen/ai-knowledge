import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "discovery.py"


class Discovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def package(self, kind="skill", name="demo"):
        tests = self.root / "agent" / (kind + "s") / name / "tests"
        tests.mkdir(parents=True)
        (tests.parent / "manifest.yaml").write_text(f"kind: {kind}\nname: {name}\n")
        return tests

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, *args[:1], CLI, self.root, *args[1:]],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        return result.stdout if ok else result.stderr

    def test_local_names(self):
        packages = [self.package(), self.package("module", "core/demo")]
        manifests = list(self.root.rglob("manifest.yaml"))
        for tests in packages:
            (tests / "suites.yaml").write_text("suites: [{id: smoke, runner: bash, path: check.sh}]")
            (tests / "check.sh").write_text(f"echo {tests}\n")
        for identity, tests in zip(["skill:demo:smoke", "module:core/demo:smoke"], packages):
            self.assertEqual(self.cli("-B", "--suite", identity).strip(), str(tests))
            self.assertIn(identity, self.cli("-B", "--suite", "smoke", ok=False))
        self.assertEqual(manifests, list(self.root.rglob("manifest.yaml")))

    def test_contract_data_runs_and_rejects_drift(self):
        tests = self.package("module", "core/collaboration/workflow/demo")
        with (tests.parent / "manifest.yaml").open("a") as manifest:
            manifest.write("exports: {contract: rule.md}\ndistribution: {include: [rule.md], dev: [tests]}\n")
        (tests / "contract-cases.json").write_text('["required"]')
        contract = tests.parent / "rule.md"
        contract.write_text("required")
        self.assertIn("demo", self.cli("-B", "--strict"))
        self.cli("-B", "--suite", "demo")
        contract.write_text("changed")
        self.assertIn("required", self.cli("-B", "--suite", "demo", ok=False))

    def test_duplicate(self):
        tests = self.package()
        (tests / "check.sh").write_text("true")
        source = tests / "suites.yaml"
        source.write_text("suites:\n" + "- {id: a, runner: bash, path: check.sh}\n" * 2)
        error = self.cli("-B", ok=False)
        for part in (str(source), "skill:demo:a", "[0]", "[1]"):
            self.assertIn(part, error)

    def test_escape(self):
        tests = self.package()
        (self.root / "outside").write_text("true")
        (tests / "link").symlink_to(self.root / "outside")
        (tests / "suites.yaml").write_text("suites: [{id: x, runner: bash, path: link}]")
        self.assertIn("outside", self.cli("-B", ok=False))

    def test_unknown_layout(self):
        tests = self.package()
        (tests / "odd.rb").write_text("exit")
        self.assertIn(str(tests), self.cli("-B", "--strict", ok=False))
        result = subprocess.run([sys.executable, CLI, self.root], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "[]")
        self.assertIn("warning", result.stderr)
        self.assertIn(str(tests), result.stderr)

    def test_inferred_unittest_requires_cases(self):
        tests = self.package()
        script = tests / "test_demo.py"
        script.write_text("pass")
        self.assertIn("0 tests", self.cli("-B", "--suite", "demo", ok=False))
        script.write_text("import unittest\nclass Demo(unittest.TestCase):\n def test_ok(self): print('ok')")
        self.assertEqual(self.cli("-B", "--suite", "demo").strip(), "ok")

    def test_inferred_unittest_imports_source_modules(self):
        tests = self.package("module", "demo")
        (tests.parent / "__init__.py").write_text("VALUE = 'source-module'\n")
        (tests / "test_demo.py").write_text(
            "import unittest\n"
            "from modules.demo import VALUE\n"
            "class Demo(unittest.TestCase):\n"
            " def test_ok(self): print(VALUE)\n"
        )
        self.assertEqual(self.cli("-B", "--suite", "demo").strip(), "source-module")

    def test_missing_parser(self):
        self.package()
        error = self.cli("-S", ok=False)
        self.assertIn("manifest.yaml", error)
        self.assertIn("yaml", error)

    def test_cases_and_mixed_layout(self):
        tests = self.package()
        cases = tests / "cases"
        cases.mkdir()
        (cases / "one.sh").write_text("echo first")
        self.assertEqual(self.cli("-B", "--suite", "demo").strip(), "first")
        (tests / "test_other.py").write_text("pass")
        self.assertIn("unrecognized", self.cli("-B", "--strict", ok=False))

    def test_invalid_declaration(self):
        tests = self.package()
        for body in ("[]", "[{id: x, runner: unknown, path: .}]", "[{id: x, runner: bash, path: .}]"):
            (tests / "suites.yaml").write_text("suites: " + body)
            self.assertIn("suites.yaml", self.cli("-B", ok=False))

    def test_pytest(self):
        tests = self.package()
        (tests / "suites.yaml").write_text("suites: [{id: x, runner: pytest, path: test_x.py}]")
        (tests / "test_x.py").write_text("def test_x(): pass")
        self.assertIn("1 passed", self.cli("-B", "--suite", "x"))

    def test_malformed_yaml(self):
        tests = self.package()
        (tests / "suites.yaml").write_text("suites: [")
        error = self.cli("-B", ok=False)
        self.assertIn(str(tests), error)
        self.assertNotIn("Traceback", error)

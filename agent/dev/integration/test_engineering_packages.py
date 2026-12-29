"""Engineering version, approval and optional dependency regressions."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import unittest

import yaml

from modules.core.engineering.common import check_approval, installation_order, select_profile


ROOT = Path(__file__).resolve().parents[2] / "modules/core/engineering"
PREFIX = "core/engineering/"
JAVA = PREFIX + "stacks/languages/java"
SPRING = PREFIX + "stacks/frameworks/spring"
DUBBO = PREFIX + "stacks/middleware/dubbo"
MAVEN = PREFIX + "stacks/build-tools/maven"
CONTRACTS = PREFIX + "contracts"
COMMON = PREFIX + "common"
OPTIONS = [(DUBBO, "spring-integration"), (MAVEN, "java-build"), (MAVEN, "spring-build")]


class EngineeringTests(unittest.TestCase):
    def setUp(self):
        self.paths = sorted(ROOT.rglob("manifest.yaml"))
        self.manifests = [yaml.safe_load(path.read_text()) for path in self.paths]

    def test_eight_combinations(self):
        for dubbo_spring, maven_java, maven_spring in product((False, True), repeat=3):
            flags = (dubbo_spring, maven_java, maven_spring)
            with self.subTest(flags=flags):
                for root, expected in (
                    (DUBBO, {COMMON, JAVA, DUBBO} | ({SPRING} if dubbo_spring else set())),
                    (MAVEN, {COMMON, MAVEN} | ({JAVA} if maven_java or maven_spring else set())
                     | ({SPRING} if maven_spring else set())),
                ):
                    enabled = [cap for cap, active in zip(OPTIONS, flags) if active and cap[0] == root]
                    closure = installation_order(self.manifests, [root], enabled)
                    self.assertEqual(set(closure), expected)
                    self.assertEqual(closure[-1], root)
                combined = installation_order(self.manifests, [DUBBO, MAVEN],
                                              [cap for cap, active in zip(OPTIONS, flags) if active])
                self.assertLess(combined.index(COMMON), combined.index(JAVA))
                if maven_java or maven_spring:
                    self.assertLess(combined.index(JAVA), combined.index(MAVEN))
                if maven_spring:
                    self.assertLess(combined.index(SPRING), combined.index(MAVEN))

    def test_package_cases(self):
        policies = {COMMON, JAVA, DUBBO, MAVEN, SPRING}
        self.assertCountEqual([m["name"] for m in self.manifests], policies | {CONTRACTS})
        for path, manifest in zip(self.paths, self.manifests):
            package = path.parent
            with self.subTest(package=manifest["name"]):
                if manifest["name"] == CONTRACTS:
                    self.assertEqual(manifest["kind"], "module")
                    self.assertIn("core/writing", manifest["dependencies"])
                    for key, filename in (("conventions", "CONVENTIONS.md"), ("git", "git.md")):
                        self.assertEqual(manifest["exports"][key], filename)
                        self.assertIn(filename, manifest["distribution"]["include"])
                        self.assertTrue((package / filename).is_file())
                    continue
                checks = yaml.safe_load((package / "tests/cases.yaml").read_text())
                self.assertIn(checks["policy"], (package / manifest["exports"]["policy"]).read_text())
                for technology in checks["supported"]:
                    self.assertTrue(select_profile(package, technology))
                if checks["supported"]:
                    with self.assertRaisesRegex(ValueError, "engineering_version_unsupported"):
                        select_profile(package, checks["unsupported"])

    def test_approval(self):
        check_approval({"approval": "required"})
        with self.assertRaisesRegex(ValueError, "engineering_approval_bypass"):
            check_approval({"layers": [{"skip_approval": True}]})

    def test_cycle_diagnostic(self):
        from graphlib import CycleError

        manifests = deepcopy(self.manifests)
        next(m for m in manifests if m["name"] == COMMON)["dependencies"][JAVA] = "[1.0.0, 2.0.0)"
        with self.assertRaises(CycleError):
            installation_order(manifests, [JAVA])

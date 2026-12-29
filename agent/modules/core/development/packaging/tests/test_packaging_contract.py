from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from modules.core.development.packaging import closure, release, satisfies, validate


def package(name, kind="module", **kwargs):
    return dict(schema=2, contract="1.0.0", name=name, kind=kind, version="2026.1219.1",
                exports={"api": "api.py"}, distribution={"include": ["api.py"]}, **kwargs)


class PackageTests(TestCase):
    def test_range(self):
        self.assertTrue(satisfies("1.0.10", "[1.0.2, 2.0.0)"))
        self.assertFalse(satisfies("2.0.0", "[1.0.2, 2.0.0)"))
        for value in ("2026.0229.1", "2026.1219.0", "1.0", "2026.12.19.1"):
            with self.assertRaises(ValueError):
                release(value)

    def test_reject_invalid(self):
        for field, value in (("name", "../a"), ("schema_version", 2),
                             ("dependencies", {"a": ""}), ("exports", {"x": "../private"}),
                             ("distribution", {"include": ["other.py"]})):
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate({**package("a"), field: value})

    def test_identity_and_dev(self):
        items = [package("a", dev_dependencies={"mock": "[1.0.0, 2.0.0)"}), package("a", "skill", dependencies={"a": "[1.0.0, 2.0.0)"})]
        self.assertEqual(closure(items, [("skill","a")]), [("module","a"), ("skill","a")])
        with self.assertRaises(ValueError):
            closure(items + items)

    def test_static_and_selected_install(self):
        a = package("a", dependencies={"b": "[1.0.0, 2.0.0)"})
        b = package("b", dependencies={"a": "[1.0.0, 2.0.0)"})
        with self.assertRaisesRegex(ValueError, "cycle"):
            closure([a,b])
        self.assertEqual(closure([a,b,package("c")], [("module","c")]), [("module","c")])
        with self.assertRaisesRegex(ValueError, "cycle"):
            closure([a,b], [("module","a")])

    def test_enabled(self):
        a = package("a", capabilities={"opt": {"b": "[1.0.0, 2.0.0)"}})
        b = package("b", dependencies={"a": "[1.0.0, 2.0.0)"})
        self.assertEqual(len(closure([a,b])), 2)
        with self.assertRaisesRegex(ValueError, "cycle"):
            closure([a,b], enabled={("module","a"): ["opt"]})
        with self.assertRaisesRegex(ValueError, "missing"):
            closure([a], enabled={("module","a"): ["opt"]})
        with self.assertRaisesRegex(ValueError, "contract mismatch"):
            closure([a,package("c", dependencies={"a": "[2.0.0, 3.0.0)"})])

    def test_package_boundary(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "api.py").touch()
            self.assertEqual(validate(package("a"), root), ("module", "a"))
            (root / "src").mkdir()
            (root / "src/link").symlink_to(root.parent)
            invalid = package("a")
            invalid["distribution"]["include"].append("src")
            with self.assertRaisesRegex(ValueError, "redirected"):
                validate(invalid, root)

    def test_disabled_and_development_do_not_pull_providers(self):
        app = package("app", capabilities={"query": {"store": "[1.0.0, 2.0.0)"}},
                      dev_dependencies={"fixture": "[1.0.0, 2.0.0)"})
        self.assertEqual(closure([app]), [("module", "app")])
        enabled = {("module", "app"): ["query"]}
        self.assertEqual(closure([app, package("store")], enabled=enabled),
                         [("module", "store"), ("module", "app")])
        with self.assertRaisesRegex(ValueError, "missing capability"):
            closure([app], enabled={("module", "app"): ["absent"]})

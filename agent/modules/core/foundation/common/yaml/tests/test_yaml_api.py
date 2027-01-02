from unittest import TestCase

from modules.core.foundation.common import yaml


class YamlTests(TestCase):
    def test_ordered_round_trip(self):
        raw = "z: 中文\na: '001'\nb: true\nc: null\n".encode()
        data = yaml.loads(raw)
        self.assertEqual(data, {"z": "中文", "a": "001", "b": True, "c": None})
        self.assertEqual(yaml.dumps(data).encode(), raw)

    def test_mapping_keys_after_construction(self):
        self.assertEqual(yaml.loads("x: &x {a: 1}\ny: {<<: *x, b: 2}")["y"],
                         {"a": 1, "b": 2})
        for source in ("a: 1\na: 2", "x: {true: a, 1: b}", "&k a: b\n*k : c",
                       "x: &x {a: 1}\ny: {<<: *x, a: 2}"):
            with self.assertRaises(yaml.YamlError) as error:
                yaml.loads(source)
            self.assertEqual(error.exception.category, "duplicate_key")
            self.assertGreater(error.exception.line, 0)
            self.assertGreater(error.exception.column, 0)
        self.assertEqual(yaml.loads("[{2: a}]"), [{2: "a"}])
        with self.assertRaises(yaml.YamlError):
            yaml.loads("[{2: a}]", string_keys=True)

    def test_ordered_map_checks_keys_across_entries(self):
        for source in ("!!omap [{a: 1}, {a: 2}]", "x: !!omap [{true: a}, {1: b}]"):
            with self.subTest(source=source):
                with self.assertRaises(yaml.YamlError) as error:
                    yaml.loads(source)
                self.assertEqual(error.exception.category, "duplicate_key")
                self.assertEqual(error.exception.column, source.rindex("{") + 2)
        recursive = yaml.loads("&x !!omap [{a: *x}]")
        self.assertIs(recursive[0][1], recursive)
        self.assertEqual(yaml.loads("!!omap [{b: 1}, {a: 2}]"), [("b", 1), ("a", 2)])
        self.assertEqual(yaml.loads("!!pairs [{a: 1}, {a: 2}]"), [("a", 1), ("a", 2)])

    def test_nested_collection_tags_are_checked_before_construction(self):
        for source, column in (
            ("!!omap [!bad {a: 1}]", 9),
            ("x: !!pairs [!!python/object:secret {a: 1}]", 13),
            ("{<<: !!omap [{a: 1,b: 2}]}", 6),
            ("{<<: !!omap [{a: 1}]}", 6),
            ("{<<: !!pairs [{a: 1}]}", 6),
            ("{<<: !!set {a: null}}", 6),
            ("{<<: [{a: 1}, !!set {b: null}]}", 15),
            ("{<<: {<<: !!pairs []}}", 11),
            ("{s: &s !!set {a: null}, x: {<<: *s}}", 5),
            ("x: {<<: !bad {a: 1}}", 9),
            ("x: {<<: !bad [{a: 1}]}", 9),
            ("x: {<<: [{a: 1}, !bad {b: 2}]}", 18),
            ("x: {<<: {<<: !!str {a: 1}}}", 14),
        ):
            for strict in (False, True):
                with self.subTest(source=source, strict=strict):
                    with self.assertRaises(yaml.YamlError) as error:
                        yaml.loads(source, string_keys=strict)
                    self.assertEqual(str(error.exception), f"parse at 1:{column}")

    def test_invalid_timestamp_reports_location_without_payload(self):
        with self.assertRaises(yaml.YamlError) as error:
            yaml.loads("!!timestamp secret")
        self.assertEqual(str(error.exception), "parse at 1:1")

    def test_scalar_conversion_errors_point_to_tag(self):
        for tag in ("int", "float", "bool", "timestamp", "binary"):
            with self.subTest(tag=tag):
                with self.assertRaises(yaml.YamlError) as error:
                    yaml.loads(f"x: !!{tag} secret")
                self.assertEqual(str(error.exception), "parse at 1:4")

    def test_damage_is_reported_without_payload(self):
        for source in (b"\xff", "secret".encode("utf-16"), "!secret a",
                       "!!python/object:secret {}", "secret: [", "secret\n---\na",
                       "? [secret]\n: a", "!!int secret", "!!timestamp 2024-99-99"):
            with self.subTest(source=source):
                with self.assertRaises(yaml.YamlError) as error:
                    yaml.loads(source)
                self.assertNotIn("secret", str(error.exception))
        with self.assertRaises(yaml.YamlError):
            yaml.dumps(object())

    def test_historical_manifest_bytes(self):
        from pathlib import Path

        raw = (Path(__file__).parents[2] / "markdown/manifest.yaml").read_bytes()
        self.assertEqual(yaml.dumps(yaml.loads(raw), allow_unicode=False,
                                    sort_keys=False).encode(), raw)
        self.assertEqual(yaml.dumps({"z": 1, "a": 2}, sort_keys=True), "a: 2\nz: 1\n")

    def test_contract_upgrade_preserves_old_lock(self):
        from pathlib import Path
        from modules.platform.distribution.resolution import v2

        common = Path(__file__).resolve().parents[2]
        context = dict(source="git.example/team/repo", snapshot="a" * 40,
                       platform="linux-arm64")

        def candidate(raw):
            return v2.Candidate(**context, manifest=raw, artifact=raw)

        runtime = candidate((common / "runtime/manifest.yaml").read_bytes())
        for name, release, previous, minimum in (
            ("filesystem", "2026.1219.2", "1.2.0", "1.3.0"),
            ("git", "2026.1219.1", "1.0.0", "1.1.0"),
            ("markdown", "2026.1219.1", "1.0.0", "1.1.0"),
        ):
            with self.subTest(name=name):
                raw = (common / name / "manifest.yaml").read_bytes()
                manifest = yaml.loads(raw)
                key = ("module", manifest["name"])
                legacy = {key: f"[{previous}, 2.0.0)"}
                required = {key: f"[{minimum}, 2.0.0)"}
                old = candidate(yaml.dumps(dict(manifest, version=release,
                                                contract=previous)).encode())
                lock = v2.solve(legacy, [old, runtime], **context).lock
                frozen = v2.dump_lock(lock)
                with self.assertRaises(v2.PackageResolveError):
                    v2.solve(required, [old, runtime], **context)
                self.assertEqual(manifest["contract"], minimum)
                current = candidate(raw)
                pool = [old, runtime, current]
                self.assertEqual(v2.replay(frozen, pool, **context), lock)
                with self.assertRaises(ValueError):
                    v2.replay(frozen, [current, runtime], **context)
                upgrade = v2.solve(legacy, pool, installed=lock, upgrade=[key], **context)
                self.assertEqual(set(upgrade.changes), {key})
                self.assertEqual(v2.dump_lock(lock), frozen)
                for roots in (legacy, required):
                    plan = v2.solve(roots, [current, runtime], **context)
                    self.assertEqual(plan.lock["packages"][-1]["version"], "2027.0102.1")
                if name == "git":
                    with self.assertRaises(v2.PackageResolveError):
                        v2.solve(required, [current], **context)

    def test_isolated_install(self):
        import subprocess
        import sys
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from modules.platform.distribution.installation import Install, managed

        root = Path(__file__).resolve().parents[7]
        prefix = "core/foundation/common/"
        calls = {
            "filesystem": (
                "import hashlib; "
                "assert filesystem.snapshot(sys.argv[2], 'sample.txt').digest "
                "== hashlib.sha256(b'fixture').hexdigest()"
            ),
            "git": "assert git.inspect(sys.argv[1])['root']",
            "markdown": "assert markdown.is_paragraph_line(b'text')",
            "yaml": "assert yaml.loads('ok') == 'ok'",
        }
        for requested in [*((name,) for name in calls), ("git", "yaml"), tuple(calls)]:
            expected = set(requested)
            if "git" in expected:
                expected.add("runtime")
            with TemporaryDirectory() as tmp:
                home = Path(tmp).resolve()
                install = Install(home, meta=root, packages=[prefix + p for p in requested])
                plan = install.preview()
                install.apply(plan["approval"], gate=lambda repo: repo == root)
                lock = managed.read(home)["lock"]
                self.assertEqual(lock, plan["lock"])
                self.assertEqual({p["name"] for p in lock["packages"]},
                                 {prefix + p for p in expected})
                store = home / ".agents"
                script = "import sys; from modules.core.foundation.common import " + ", ".join(requested) + "; "
                if "filesystem" in requested:
                    (home / "sample.txt").write_bytes(b"fixture")
                check = script + "; ".join(calls[name] for name in requested)
                flags = "-E" if "yaml" in expected else "-ES"
                subprocess.run([sys.executable, flags, "-c", check, str(root), str(home)],
                               cwd=store, check=True)
                if "yaml" not in expected:
                    continue
                for version in (None, "5.4", "7.0"):
                    setup = ""
                    if version:
                        setup = f"import sys, types; sys.modules['yaml'] = types.SimpleNamespace(__version__='{version}'); "
                    result = subprocess.run([sys.executable, "-ES", "-c",
                                             setup + script + "yaml.loads('ok')"],
                                            cwd=store, text=True, capture_output=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("PyYAML>=6,<7", result.stderr)
                    if version:
                        self.assertIn(version, result.stderr)

    def test_explicit_tags_cannot_bypass_validation(self):
        for source in ("!!bool secret", "!!pairs [{1: a}]", "!!omap [{1: a}]",
                       "{<<: {a: 1}, <<: {b: 2}}"):
            with self.subTest(source=source), self.assertRaises(yaml.YamlError):
                yaml.loads(source, string_keys=True)
        self.assertEqual(yaml.loads("{<<: !!seq [!!map {a: 1}]}"), {"a": 1})
        self.assertEqual(yaml.loads("{<<: [{a: 1}, {b: 2}]}"), {"a": 1, "b": 2})

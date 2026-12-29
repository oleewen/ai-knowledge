"""发行计划按契约选版，精确复现并核验 Git 制品。"""
import unittest
from modules.platform.distribution import resolution
from modules.platform.distribution.installation import official
from modules.platform.distribution.publishing import stable
from release_support import ReleaseFixture, SPAN, _snapshot, _sha


class ReleasePlanTests(ReleaseFixture, unittest.TestCase):
    def test_same_day_serial_ten_sorts_above_two(self):
        self.package("core/foundation", "2026.1216.2")
        self.package("docs-publish", "2026.1216.1", {"core/foundation": SPAN}, "skill")
        self.commit(self.repo)
        low = stable.build(self.repo, ("module", "core/foundation"))
        first = self.plan("skill:docs-publish", "2026.1216.2", record=True)
        self.assertEqual([row["tag"] for row in first["releases"]],
                         ["modules/core/foundation/v2026.1216.2", "skills/docs-publish/v2026.1216.1"])
        self.package("core/foundation", "2026.1216.10")
        self.commit(self.repo)
        second = self.plan("skill:docs-publish", "2026.1216.10", record=True)
        self.assertEqual([row["tag"] for row in second["releases"]], ["modules/core/foundation/v2026.1216.10"])
        ctx, pool, _ = official.catalog(resolution.official.Index())
        sentinel = self.root / "keep"
        sentinel.write_text("stay")
        before = _snapshot(self.root)
        lock = resolution.solve({("skill", "docs-publish"): None}, pool, **ctx).lock
        self.assertEqual([r["name"] for r in lock["packages"]], ["core/foundation", "docs-publish"])
        foundation, skill = lock["packages"]
        self.assertEqual(foundation["version"], "2026.1216.10")
        self.assertNotEqual(foundation["artifact_sha256"], _sha(low.raw))
        for row, kind, name, version in ((foundation, "module", "core/foundation", "2026.1216.10"),
                                         (skill, "skill", "docs-publish", "2026.1216.1")):
            self.assertEqual((row["kind"], row["name"], row["version"]), (kind, name, version))
            self.assertEqual(row["artifact_sha256"], _sha(stable.build(self.repo, (kind, name)).raw))
            artifact = self.origin / "releases" / version / name
            self.assertEqual(_sha(artifact.read_bytes()), row["artifact_sha256"])
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual(sentinel.read_text(), "stay")

    def versions(self):
        for serial in (2, 10):
            number = f"2026.1216.{serial}"
            self.package("core/foundation", number, contract=f"1.0.{serial}")
            self.commit(self.repo)
            plan = self.plan("module:core/foundation", number, record=True)
            self.assertEqual(plan["releases"][0]["tag"], "modules/core/foundation/v" + number)
        return official.catalog(resolution.official.Index())

    def test_upper_bound_excludes_same_day_serial_ten(self):
        ctx, pool, _ = self.versions()
        self.package("core/engineering", "2026.1216.1", {"core/foundation": "[1.0.0, 1.0.10)"})
        self.commit(self.repo)
        from modules.platform.distribution.installation import artifacts
        pool.append(artifacts.candidate(stable.build(self.repo, ("module", "core/engineering")).raw, **ctx))
        before = _snapshot(self.root)
        lock = resolution.solve({("module", "core/engineering"): None}, pool, **ctx).lock
        self.assertEqual([(r["name"], r["version"]) for r in lock["packages"]],
                         [("core/foundation", "2026.1216.2"), ("core/engineering", "2026.1216.1")])
        self.assertEqual(_snapshot(self.root), before)

    def test_conflict_chain_is_not_a_partial_plan(self):
        self.package("a", "2026.1216.1", {"b": SPAN})
        self.package("b", "2026.1216.1", {"a": SPAN})
        self.commit(self.repo)
        before = _snapshot(self.root)
        with self.assertRaises(resolution.PackageResolveError) as caught:
            self.plan("module:a", "2026.1216.1")
        self.assertEqual(caught.exception.chain, "a -> b -> a")
        self.assertEqual(str(caught.exception), caught.exception.chain)
        self.assertEqual(_snapshot(self.root), before)

    def test_valid_lock_reuses_exact_version(self):
        self.versions()
        index = resolution.official.Index()
        bundle = index.select("2026.1216.2")
        ctx, pool, _ = official.catalog(index, bundle)
        before = _snapshot(self.root)
        lock = resolution.replay(bundle[0], pool, **ctx)
        self.assertEqual(len(lock["packages"]), 1)
        row = lock["packages"][0]
        self.assertEqual((row["name"], row["version"]), ("core/foundation", "2026.1216.2"))
        self.assertEqual(row["artifact_sha256"], _sha((self.origin / "releases/2026.1216.2/core/foundation").read_bytes()))
        self.assertEqual(_snapshot(self.root), before)

    def test_digest_mismatch_raises_and_leaves_tree(self):
        self.package("alpha", "2026.1216.1")
        self.commit(self.repo)
        self.plan("module:alpha", "2026.1216.1", record=True)
        (self.origin / "releases/2026.1216.1/alpha").write_bytes(b"not-the-artifact")
        self.commit(self.origin)
        sentinel = self.root / "keep"
        sentinel.write_text("preview-root")
        before = _snapshot(self.root)
        with self.assertRaisesRegex(ValueError, "制品摘要不符.*alpha"):
            self.plan("module:alpha", "2026.1216.2")
        self.assertEqual(_snapshot(self.root), before)
        self.assertEqual(sentinel.read_text(), "preview-root")

    def test_unchanged_package_is_omitted_from_releases(self):
        self.package("core/foundation", "2026.1216.1")
        self.package("core/engineering", "2026.1216.2", {"core/foundation": SPAN})
        self.commit(self.repo)
        self.plan("module:core/engineering", "2026.1216.2", record=True)
        self.package("core/engineering", "2026.1216.3", {"core/foundation": SPAN})
        self.commit(self.repo)
        before = _snapshot(self.root)
        plan = self.plan("module:core/engineering", "2026.1216.3")
        self.assertEqual([r["name"] for r in plan["lock"]["packages"]], ["core/foundation", "core/engineering"])
        self.assertEqual([r["name"] for r in plan["releases"]], ["core/engineering"])
        row = plan["releases"][0]
        self.assertEqual(row["version"], "2026.1216.3")
        self.assertEqual(row["digest"], _sha(stable.build(self.repo, ("module", "core/engineering")).raw))
        self.assertEqual(row["tag"], "modules/core/engineering/v2026.1216.3")
        self.assertEqual(_snapshot(self.root), before)

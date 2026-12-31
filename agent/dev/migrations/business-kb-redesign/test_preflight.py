"""03 隔离预检。只读固定提交，不能以工作区内容代替旧库存。"""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest

import yaml

from modules.knowledge.federation.operations import fingerprint
from modules.knowledge.federation.platform_supply import query_supply
from modules.knowledge.federation.recovery import RecoveryError, rollback


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PIN = "2c0b9e5694f2206f71589ec4d068e4eb8686d51e"
LIBRARIES = ("enterprise", "business", "system", "application",
             "agent/dev/integration/fixtures/fulfilment/docs",
             "agent/dev/integration/fixtures/technology-service/docs")


def git(*args):
    return subprocess.check_output(["git", "--no-pager", "-c", "color.ui=false", *args], cwd=ROOT, text=True)


class Preflight(unittest.TestCase):
    def test_visible_identities_and_reference_locations_at_source_commit(self):
        stock = yaml.safe_load((HERE / "inventory.yaml").read_text())
        self.assertEqual(PIN, stock["commit"])
        self.assertCountEqual(LIBRARIES, stock["libraries"])
        for library in LIBRARIES:
            rows = git("grep", "-h", '^  id: "[A-Z]', PIN, "--", library + "/knowledge")
            ids = [yaml.safe_load(row)["id"] for row in rows.splitlines()]
            self.assertCountEqual(ids, stock["libraries"][library], library)

        # 包含链接路径、序列化字段、叙述及静态库缺少主定义的 ACT-VIEW。
        tokens = {key.split("/")[-1] for ids in stock["libraries"].values() for key in ids}
        tokens.add("ACT-VIEW")
        pattern = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, tokens)) + r")(?![\w-])",
                             re.ASCII)
        locations = {}
        for row in git("grep", "-n", "-E", "[A-Z]+-", PIN, "--", *LIBRARIES).splitlines():
            _, path, number, line = row.split(":", 3)
            for key in set(pattern.findall(line)):
                locations.setdefault(path, {}).setdefault(key, []).append(int(number))
        self.assertEqual(locations, stock["references"])

    def test_business_batch_restores_only_unchanged_outputs(self):
        drill = yaml.safe_load((HERE / "inventory.yaml").read_text())["drill"]
        self.assertEqual(["BP-EXAMPLE", "PL-EXAMPLE"], [Path(p).stem for p in drill["batch"]])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            before, after = {}, {}
            for name in [*drill["batch"], drill["outside"]]:
                self.assertTrue(name.startswith("business/knowledge/") and ".." not in Path(name).parts)
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(git("show", f"{PIN}:{name}"))
                before[name] = fingerprint(path)
                if name in drill["batch"]:
                    backup = root / "backup" / name
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    backup.write_bytes(path.read_bytes())
                    self.assertEqual(before[name], fingerprint(backup))
                    path.write_bytes(path.read_bytes() + b"\n<!-- rehearsal -->\n")
                    after[name] = fingerprint(path)

            bp, pl = drill["batch"]
            for name in [bp, drill["outside"]]:
                path = root / name
                path.write_bytes(path.read_bytes() + b"external edit\n")
            external = {name: fingerprint(root / name) for name in (bp, drill["outside"])}

            # 倒序恢复 PL、BP。遇外改保留现场，再次尝试也不能覆盖。
            rollback(root / "backup" / pl, root / pl, authorized=True, expected=after[pl])
            for _ in range(2):
                with self.assertRaisesRegex(RecoveryError, "保留外部编辑"):
                    rollback(root / "backup" / bp, root / bp, authorized=True, expected=after[bp])
            self.assertEqual(before[pl], fingerprint(root / pl))
            self.assertEqual(external, {name: fingerprint(root / name) for name in external})

    def test_invisible_supplier_leaves_an_unresolved_reference(self):
        stock = yaml.safe_load((HERE / "inventory.yaml").read_text())
        supplier = stock["supply"]["supplier"]
        self.assertEqual(LIBRARIES[-1], supplier)
        with TemporaryDirectory() as tmp:
            docs = {}
            for library in ("enterprise", "business", supplier):
                root = Path(tmp) / library
                root.mkdir(parents=True)
                layer = "enterprise" if library == "enterprise" else "business"
                (root / ".docsconfig").write_text(f"KNOWLEDGE_TYPE={layer}\n")
                docs[library] = root / "docs"
                files = git("ls-tree", "-r", "--name-only", PIN, "--", library + "/knowledge")
                for source in files.splitlines():
                    if Path(source).stem not in {"BS-EXAMPLE", "BS-TECH", "TC-MESSAGE",
                                                "PL-EXAMPLE", "PL-PLATFORM-EXAMPLE"}:
                        continue
                    path = docs[library] / Path(source).relative_to(library)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(git("show", f"{PIN}:{source}"))

            visible = [docs["enterprise"], docs["business"]]
            partial = query_supply(visible, "PL-EXAMPLE")
            self.assertEqual(["TC-MESSAGE"], partial["consumes"])
            self.assertEqual(stock["supply"]["unresolved"], partial["unresolved"])
            visible.append(docs[supplier])
            self.assertEqual([], query_supply(visible, "PL-EXAMPLE")["unresolved"])
            self.assertEqual(["PL-EXAMPLE"], query_supply(visible, "PL-PLATFORM-EXAMPLE")["consumers"])

"""工单 04 的受管目录，仅复制所选包的运行资源。"""
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

AGENT = Path(__file__).resolve().parents[3]
MODEL = "knowledge/ontology/model"
ENGINE = "knowledge/ontology/engine"
FEDERATION = "knowledge/federation"
SKILL = "kn-ontology"
SCHEMA = Path("modules") / MODEL / "schemas/schema.json"
DELTA = yaml.safe_load(Path(__file__).with_name("distribution-04.yaml").read_text())


def candidate(key):
    from modules.core.development.packaging import load
    return load(AGENT / key)


def install(store, root, *, omit=None):
    selected = set()

    def visit(key, ancestors):
        if key in ancestors:
            raise ValueError(f"cycle: {ancestors} -> {key}")
        if key in selected:
            return
        source = AGENT / key
        manifest = candidate(key)
        for name in manifest.get("dependencies", {}):
            if (key, name) != omit:
                visit("modules/" + name, ancestors + [key])
        for entry in manifest["distribution"]["include"]:
            src, dst = source / entry, store / key / entry
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                shutil.copyfile(src, dst)
        selected.add(key)

    visit(root, [])
    return selected


def imported_modules(path):
    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module + "." + alias.name for alias in node.names]
        elif isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id == "_module" and node.args
              and isinstance(node.args[0], ast.Constant)):
            names = [node.args[0].value]
        else:
            continue
        for name in names:
            if name.startswith("modules."):
                yield name[8:].replace(".", "/")


def undeclared(path, allowed):
    return {target for target in imported_modules(path)
            if not any(target.startswith(dep + "/") or target == dep for dep in allowed)}


class ManagedOntologyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.store = self.repo / ".agents"

    def run_python(self, *args):
        result = subprocess.run([sys.executable, "-I", "-B", *args], cwd=self.repo,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        return json.loads(result.stdout)

    def run_generate(self, expression):
        return subprocess.run(
            [sys.executable, "-IB", "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); "
             "from modules.knowledge.ontology import cli; "
             f"raise SystemExit({expression})", self.store],
            cwd=self.repo, capture_output=True, text=True,
        )

    def test_generate_without_engine_refuses_before_writing(self):
        selected = install(self.store, "modules/knowledge/ontology/cli")
        self.assertNotIn("modules/" + ENGINE, selected)
        generated = self.store / "modules" / MODEL / "generated"

        def snapshot():
            return {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in generated.iterdir()}

        before = snapshot()
        result = self.run_generate("cli.generate()")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("NOT_RUN", result.stdout)
        self.assertIn("engine", result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(snapshot(), before)
        command = self.run_generate("cli.main(['generate', '--json'])")
        self.assertEqual(command.returncode, 2, command.stderr)
        payload = json.loads(command.stdout)
        self.assertEqual(payload["status"], "NOT_RUN")
        self.assertEqual(payload["errors"][0]["code"], "DEPENDENCY_MISSING")
        self.assertIn("engine", payload["errors"][0]["message"])
        cli_root = "modules/knowledge/ontology/cli"
        entry = self.store / cli_root / candidate(cli_root)["exports"]["command"]
        direct = subprocess.run(
            [sys.executable, "-B", entry, "generate", "--json"],
            cwd=self.repo, env={"PYTHONPATH": str(self.store)}, capture_output=True, text=True,
        )
        self.assertEqual(direct.returncode, 2, direct.stderr)
        self.assertEqual(json.loads(direct.stdout), payload)
        self.assertEqual(snapshot(), before)

    def test_generate_rebuilds_only_exported_model_artifacts(self):
        install(self.store, "skills/" + SKILL)
        model = self.store / "modules" / MODEL
        outputs = {p.relative_to(model).as_posix() for p in (model / "generated").iterdir()}
        self.assertEqual(len(outputs), 4)
        self.assertLessEqual(outputs, set(candidate("modules/" + MODEL)["exports"].values()))
        digest = hashlib.sha256((self.store / SCHEMA).read_bytes()).hexdigest()
        for expression in ("cli.generate()", "cli.main(['generate', '--json'])"):
            with self.subTest(entry=expression):
                for path in outputs:
                    (model / path).write_bytes(b"stale")
                result = self.run_generate(expression)
                self.assertEqual(result.returncode, 0, result.stderr)
                for path in outputs:
                    self.assertIn(digest, (model / path).read_text())
                if "--json" in expression:
                    payload = json.loads(result.stdout)
                    self.assertEqual(payload["command"], "generate")
                    self.assertEqual(payload["status"], "OK")
                    self.assertCountEqual(
                        [item["path"] for item in payload["results"]],
                        [str(model / path) for path in outputs],
                    )

    def test_federation_reads_installed_model_without_engine(self):
        selected = install(self.store, "modules/" + FEDERATION)
        self.assertNotIn("modules/" + ENGINE, selected)
        digest = self.run_python("-c", """
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path('.agents').resolve()))
from modules.knowledge.federation import platform_supply
from modules.knowledge.ontology.model.src import loader
assert platform_supply.default_schema_data is loader.default_schema_data
assert loader.V2_SCHEMA_PATH == Path(sys.argv[1])
assert platform_supply.default_schema_data() == json.loads(loader.V2_SCHEMA_PATH.read_bytes())
print(json.dumps(hashlib.sha256(loader.V2_SCHEMA_PATH.read_bytes()).hexdigest()))
""", self.store / SCHEMA)
        self.assertEqual(digest, hashlib.sha256((AGENT / SCHEMA).read_bytes()).hexdigest())

    def test_engine_ignores_worktree_model(self):
        install(self.store, "modules/" + ENGINE)
        decoy = self.repo / "agent" / SCHEMA
        decoy.parent.mkdir(parents=True)
        decoy.write_text("invalid")
        digest = self.run_python("-c", """
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path('.agents').resolve()))
from modules.knowledge.ontology.engine import graph, pipeline, schema
from modules.knowledge.ontology.model.src import loader
result = pipeline.build_database(dict(repo_root=Path.cwd(), sources=[], db_path='unused.db'))
assert schema.DEFAULT_SCHEMA_PATH == loader.V2_SCHEMA_PATH == Path(sys.argv[1])
assert schema.default_schema_data() == loader.default_schema_data()
assert graph.schema_source(schema.default_schema_data()).file_hash == result.schema_hash
print(json.dumps(result.schema_hash))
""", self.store / SCHEMA)
        self.assertEqual(digest, hashlib.sha256((AGENT / SCHEMA).read_bytes()).hexdigest())

    def test_engine_entry_rejects_ancestor_model_when_managed_model_missing(self):
        entry = Path("modules") / ENGINE / "cli/main.py"
        script = self.store / entry
        script.parent.mkdir(parents=True)
        shutil.copyfile(AGENT / entry, script)
        decoy = self.repo / SCHEMA
        decoy.parent.mkdir(parents=True)
        shutil.copyfile(AGENT / SCHEMA, decoy)
        result = subprocess.run([sys.executable, "-I", "-B", script, "validate", "--help"],
                                cwd=self.repo, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(self.store), result.stderr)

    def test_standard_skill_validates_builds_and_queries(self):
        install(self.store, "skills/" + SKILL)
        script = self.store / "skills/kn-ontology/scripts/ontology.py"
        docs = self.repo / "docs"
        db = self.repo / "graph.sqlite3"
        template = self.store / "modules" / MODEL / "templates/schema-template.json"
        sha = hashlib.sha256((self.store / SCHEMA).read_bytes()).hexdigest()
        domain = json.loads(template.read_text().replace("{{REPO_DIR}}", "sample")
                            .replace("{{META_SCHEMA_SHA256}}", sha))
        domain["classes"]["ChargeBill"] = {
            "hierarchy": "VC", "subClassOf": "meta:VC", "label": "收费单"}
        (docs / "ontology").mkdir(parents=True)
        (docs / "ontology/schema.json").write_text(json.dumps(domain))
        entity = docs / "knowledge/business/VC/VC-CB/VC-CB.md"
        entity.parent.mkdir(parents=True)
        entity.write_text("""---
ontology:
  version: 1
  id: VC-CB
  type: ChargeBill
  title: 收费单
  description: 已核实。
  tags: [data, VC]
  timestamp: "2026-12-10T00:00:00+08:00"
  hierarchy: VC
  responsibility_org: 结算中心
---
# 收费单

## 关系

## 跨视角

## 详细说明

内容
""")
        args = ("--docs-dir", docs, "--db-path", db, "--json")
        self.assertEqual(self.run_python(script, "validate", *args)["status"], "PASS")
        self.assertFalse(db.exists())
        built = self.run_python(script, "build", *args)
        self.assertGreater(built["results"][0]["quad_count"], 0)
        before = db.read_bytes()
        result = self.run_python(script, "entity", "VC-CB", *args)
        self.assertIn("VC-CB", json.dumps(result["results"]))
        self.assertEqual(db.read_bytes(), before)

    def test_direct_edges_even_when_transitive_packages_are_present(self):
        selected = install(self.store, "skills/" + SKILL)
        cli, query, storage = ("knowledge/ontology/" + name for name in ("cli", "query", "storage"))
        self.assertEqual(set(candidate("skills/" + SKILL)["dependencies"]), {cli, ENGINE, "knowledge/authoring/production/build"})
        self.assertIn(query, candidate("modules/" + cli)["dependencies"])
        self.assertIn(storage, candidate("modules/" + query)["dependencies"])
        self.assertEqual(candidate("modules/" + MODEL)["contract"], "1.1.0")
        for name in (FEDERATION, ENGINE):
            deps = candidate("modules/" + name)["dependencies"]
            self.assertEqual(deps[MODEL], "[1.1.0, 2.0.0)")
        for identity in DELTA:
            kind, name = identity.split(":", 1)
            self.assertIn(kind, {"module", "skill"})
            key = f"{kind}s/{name}"
            self.assertIn(key, selected)
            manifest = candidate(key)
            deps = set(manifest.get("dependencies", {}))
            for path in (self.store / key).rglob("*.py"):
                allowed = deps | {manifest["name"]}
                if key == "modules/" + ENGINE:
                    feature = {"pipeline.py": "build", "src/query.py": "query",
                               "cli/main.py": "query"}.get(str(path.relative_to(self.store / key)))
                    if feature:
                        allowed.update(manifest["capabilities"][feature])
                self.assertEqual(undeclared(path, allowed), set(), path)

    def test_missing_direct_model_is_detected_despite_transitive_copy(self):
        for owner, entry in ((ENGINE, "schema.py"), (FEDERATION, "platform_supply.py")):
            with self.subTest(owner=owner):
                key = "modules/" + owner
                store = self.repo / owner / ".agents"
                install(store, key, omit=(key, MODEL))
                self.assertTrue((store / SCHEMA).is_file())
                allowed = {owner, *candidate(key)["dependencies"]} - {MODEL}
                self.assertTrue(undeclared(store / key / entry, allowed))

    def test_missing_skill_engine_blocks_validation(self):
        key = "skills/" + SKILL
        install(self.store, key, omit=(key, ENGINE))
        script = self.store / key / "scripts/ontology.py"
        result = subprocess.run([sys.executable, "-I", "-B", script, "validate", "--json"],
                                cwd=self.repo, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("modules.knowledge.ontology.engine", result.stderr)

    def test_engine_verifies_model_with_its_own_loader(self):
        install(self.store, "modules/" + ENGINE)
        message = self.run_python("-c", """
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path('.agents').resolve()))
from modules.knowledge.ontology.engine.src.schema import read_model
from modules.knowledge.ontology.model.src.loader import V2_SCHEMA_PATH, ModelIntegrityError
try:
    read_model(V2_SCHEMA_PATH, '0' * 64)
except ModelIntegrityError as exc:
    print(json.dumps(str(exc)))
""")
        self.assertIn("digest mismatch", message)

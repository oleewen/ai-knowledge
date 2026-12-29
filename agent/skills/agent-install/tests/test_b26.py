"""B26 · real source manifests and managed installs in disposable homes."""
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys

import pytest

from modules.core.development import packaging
from modules.core.development.skills import check_skill
from modules.platform.distribution.installation import Install

AGENT = Path(__file__).resolve().parents[3]
MODEL = "knowledge/ontology/model"
ENGINE = "knowledge/ontology/engine"
FEDERATION = "knowledge/federation"


def test_runtime_contracts_and_ontology_closure():
    manifests = [packaging.load(p.parent) for tree in ("modules", "skills")
                 for p in (AGENT / tree).rglob("manifest.yaml")]
    order = packaging.closure(manifests, [("skill", "kn-ontology")])
    assert order.index(("module", MODEL)) < order.index(("module", FEDERATION))
    assert order.index(("module", FEDERATION)) < order.index(("module", ENGINE))
    assert ("module", "knowledge/ontology/storage") in order
    old = dict(schema_version=1, version="2026.12.19.1", kind="module", name="legacy",
               exports={"api": "api.py"}, distribution={"include": ["api.py"]})
    with pytest.raises(ValueError, match="schema"):
        packaging.validate(old)


def installed(home, *args):
    result = subprocess.run([sys.executable, "-IB", *args], cwd=home,
                            env={"HOME": str(home), "PATH": os.environ["PATH"]},
                            text=True, capture_output=True)
    assert result.returncode == 0, result.stderr + result.stdout
    return result.stdout


def install(home, *packages):
    request = Install(home, AGENT.parent, packages)
    plan = request.preview()
    request.apply(plan["approval"], gate=lambda repo: "isolated-b26" if repo == AGENT.parent else None)
    return plan["lock"]


def test_default_managed_home(tmp_path):
    lock = install(tmp_path)
    skills = {r["name"] for r in lock["roots"] if r["kind"] == "skill"}
    assert len(skills) == 33
    assert skills.isdisjoint({"agent-publish", "kb-publish", "agent-repair"})
    assert {r["name"] for r in lock["roots"] if r["kind"] == "module"} == {
        "core/engineering/contracts", "core/writing", "core/foundation/scripts/lib"}
    store = tmp_path / ".agents"
    routing = store / "skills/routing.md"
    text = routing.read_text()
    targets = set(re.findall(r"\]\(([^)]+)\)", text))
    assert {f"{name}/SKILL.md" for name in skills} <= targets
    for root in (store, AGENT):
        broken = []
        for target in targets:
            path = (root / "skills" / target).resolve()
            if not path.is_relative_to(root.resolve()) or not path.is_file():
                broken.append(target)
        assert not broken, sorted(broken)
    assert "35 个可发布技能" in text
    links = tmp_path / ".codex/skills"
    assert {p.name for p in links.iterdir()} == skills
    for name in skills:
        entry = links / name / "SKILL.md"
        assert entry.resolve(strict=True) == store / "skills" / name / "SKILL.md"
        assert "agent-repair" not in entry.read_text().split("---", 2)[1]
        assert check_skill(entry.parent, runtime=True) == ("skill", name)
    assert {p.name for p in (store / "modules/platform/distribution").iterdir()} == {
        "installation", "resolution"}
    assert not any(p.name in {"tests", "dev", "evals"} for p in store.rglob("*"))
    scripts = links / "agent-install/scripts"
    assert not (scripts / "source_gate.py").exists()
    distribution = packaging.load(AGENT / "skills/agent-install")["distribution"]
    assert "scripts/source_gate.py" in distribution["dev"]
    installed(tmp_path, scripts / "install.py", "--help")
    preview = json.loads(installed(tmp_path, scripts / "install.py", "preview",
                                   "--meta", AGENT.parent, "--home", tmp_path, "--packages", MODEL))
    assert preview["regression"]["ready"] is False
    rejected = subprocess.run(
        [sys.executable, "-IB", scripts / "install.py", "apply", "--meta", AGENT.parent,
         "--home", tmp_path, "--packages", MODEL, "--approve", preview["approval"]],
        cwd=tmp_path, env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]},
        text=True, capture_output=True)
    assert rejected.returncode == 1 and "缺少回归门禁" in rejected.stderr
    removal = installed(tmp_path, links / "agent-remove/scripts/remove.py", "preview",
                        "--home", tmp_path, "--packages", "kn-ontology")
    assert json.loads(removal)["removed_roots"] == ["skill:kn-ontology"]
    installed(tmp_path, links / "agent-upgrade/scripts/upgrade.py", "--help")
    installed(tmp_path, links / "kb-install/scripts/install.py", "--help")
    ontology = links / "kn-ontology/scripts/ontology.py"
    model = store / "modules" / MODEL
    digest = hashlib.sha256((model / "schemas/schema.json").read_bytes()).hexdigest()
    template = (model / "templates/schema-template.json").read_text()
    docs = tmp_path / "docs"
    (docs / "ontology").mkdir(parents=True)
    domain = json.loads(template.replace("{{REPO_DIR}}", "sample")
                        .replace("{{META_SCHEMA_SHA256}}", digest))
    domain["classes"]["ChargeBill"] = {"hierarchy": "VC", "subClassOf": "meta:VC", "label": "收费单"}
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
    args = ("--docs-dir", docs, "--db-path", tmp_path / "graph.sqlite3", "--json")
    for action in ("validate", "build"):
        result = json.loads(installed(tmp_path, ontology, action, *args))
        assert result["status"] == "PASS", result
    query = json.loads(installed(tmp_path, ontology, "entity", "VC-CB", *args))
    assert "VC-CB" in json.dumps(query["results"])
    installed(tmp_path, "-c", """
from pathlib import Path
import sys
root = Path(".agents").resolve()
sys.path.insert(0, str(root))
from modules.platform.validation.engine import discover
from modules.platform.validation import engine
manifest = Path(engine.__file__).with_name("manifest.yaml")
assert manifest.is_relative_to(root)
rows = discover([manifest])
assert {row["name"] for row in rows} == {"structure", "relations"}
""")


@pytest.mark.parametrize("name", ["agent-repair", "platform/distribution/catalog",
                                  "platform/distribution/upgrade", "platform/distribution/bootstrap"])
def test_retired_packages_cannot_be_selected(tmp_path, name):
    with pytest.raises(ValueError, match="重装|退役"):
        Install(tmp_path, AGENT.parent, (name,)).preview()
    assert not list(tmp_path.iterdir())


def test_model_only(tmp_path):
    lock = install(tmp_path, MODEL)
    assert [(p["kind"], p["name"]) for p in lock["packages"]] == [("module", MODEL)]
    assert not (tmp_path / ".agents/skills").exists()
    installed(tmp_path, "-c", """
import json, sys
from pathlib import Path
root = Path(".agents").resolve()
sys.path.insert(0, str(root))
from modules.knowledge.ontology.model.src.loader import default_schema_data, V2_SCHEMA_PATH
assert V2_SCHEMA_PATH == root / "modules" / sys.argv[1] / "schemas/schema.json"
assert default_schema_data() == json.loads(V2_SCHEMA_PATH.read_bytes())
""", MODEL)


def test_publishing_opt_in(tmp_path):
    install(tmp_path, "agent-publish", "kb-publish")
    for name in ("agent-publish", "kb-publish"):
        installed(tmp_path, tmp_path / ".codex/skills" / name / "scripts/publish.py", "--help")


def test_engineering_profile_uses_package_release(tmp_path):
    name = "core/engineering/stacks/languages/java"
    install(tmp_path, name)
    installed(tmp_path, "-c", """
from pathlib import Path
import sys
root = Path(".agents").resolve()
sys.path.insert(0, str(root))
from modules.core.engineering.common import select_profile
assert select_profile(root / "modules" / sys.argv[1], "21")["release"] == 21
""", name)


def test_skill_checks_installed_contracts(tmp_path):
    lock = install(tmp_path, "kn-ontology")
    names = {row["name"] for row in lock["packages"]}
    assert {MODEL, ENGINE, FEDERATION, "knowledge/ontology/query", "knowledge/ontology/storage"} <= names
    assert "platform/distribution/installation" not in names
    assert check_skill(tmp_path / ".agents/skills/kn-ontology", runtime=True) == ("skill", "kn-ontology")


def test_command_and_resource_discovery_require_current_manifest(tmp_path):
    from modules.core.foundation.agent import cli, resources

    root = tmp_path / "modules/demo"
    root.mkdir(parents=True)
    manifest = root / "manifest.yaml"
    (root / "commands.json").write_text(json.dumps({
        "contract_version": "1.0", "commands": [{"name": "demo", "entry": "main"}]}))
    main = root / "main.py"
    main.write_text("def main(args): return 0")
    fields = dict(kind="module", name="demo", exports={"commands": "commands.json", "main": "main.py"},
                  distribution={"include": ["commands.json", "main.py"]})
    manifest.write_text(json.dumps(dict(fields, schema_version=1, version="2026.12.19.1")))
    with pytest.raises(resources.ExportResolveError):
        resources.resolve_export(tmp_path, "demo", "main")
    assert "module:demo@" not in cli.help_text(tmp_path)
    manifest.write_text(json.dumps(dict(fields, schema=2, version="2026.1219.1", contract="1.0.0")))
    assert resources.resolve_export(tmp_path, "demo", "main") == main
    assert "module:demo@2026.1219.1" in cli.help_text(tmp_path)


def test_legacy_records_never_overwritten(tmp_path):
    from modules.platform.distribution import installation, resolution

    with pytest.raises(ValueError):
        resolution.dump_lock({"format": 1})
    for path in (".agents/manifest.lock", ".agents/.agent-install/environment.json"):
        record = tmp_path / path
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text('{"schema":1}')
    with pytest.raises(ValueError):
        installation.read(tmp_path)
    assert all(p.read_text() == '{"schema":1}' for p in tmp_path.rglob("*") if p.is_file())

"""Run from repo root with Python -B after integration, or pass candidate agent roots."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def aggregate():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-agent", type=Path, default=Path("agent"))
    parser.add_argument("--build-agent", type=Path, default=Path("agent"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp).resolve()
        dest = stage / "agent"
        shutil.copytree("agent/modules", dest / "modules", symlinks=True)
        build = Path("modules/knowledge/authoring/production/build")
        for name in ("chapters.py", "sources.py", "manifest.yaml"):
            shutil.copyfile(args.build_agent / build / name, dest / build / name)
        model = Path("modules/knowledge/ontology/model")
        for name in ("src/definitions.py", "src/business.py", "src/delivery.py", "schemas/definitions.json"):
            shutil.copyfile(args.model_agent / model / name, dest / model / name)
        # Simulate the next release only inside the disposable tool package.
        schema = dest / model / "schemas/definitions.json"
        target = json.loads(schema.read_bytes())
        target["version"] = "definitions-2"
        schema.write_text(json.dumps(target))
        child = dest / "modules/knowledge/distribution/tests/verify_chapters.py"
        subprocess.run([sys.executable, "-B", child, "--fixture"], cwd=stage, check=True,
                       env=dict(os.environ, PYTHONPATH=str(dest)))


def business_inputs(case, chapter, git):
    enterprise = case.repo.parent / "enterprise"
    parent = enterprise / "knowledge/business/chapters/parent.md"
    parent.parent.mkdir(parents=True)
    parent.write_text("## 方案\n- 类型: BS\n- ID: BS-A\n- 属性 owner: 组织\n- 属性 goal: 交付\n"
                      "- 属性 boundary: 订单\n- 属性 enterprise_parent: 集团\n"
                      "## 订单域\n- 类型: BD\n- ID: BD-A\n")
    settings = enterprise / "settings.json"
    settings.write_text('{"ttl": 600}')
    git(enterprise, "init", "-q")
    git(enterprise, "add", ".")
    git(enterprise, "commit", "-qm", "enterprise")
    pin = git(enterprise, "rev-parse", "HEAD")
    parent.write_text("# newer snapshot\n")
    settings.write_text('{"ttl": 240}')
    git(enterprise, "commit", "-qam", "later")
    chapter.write_text("## 子域\n- 类型: BSD\n- ID: BSD-A\n- 宿主: BS-A\n- 关系 domain: BD-A\n"
                       "```yaml knowledge\nbindings:\n"
                       f"  - {{repo: config, commit: {pin}, path: settings.json, "
                       "scope: 测试, unit: 秒, field: ttl, max: 300}\n```\n")
    case.options.update(upstream=[f"{enterprise}@{pin}"], repositories={"config": enterprise})


def exercise(layer="enterprise"):
    from test_protection import Protection, git
    from modules.knowledge.distribution import upgrade
    from modules.knowledge.authoring.production.build import chapters

    case = Protection()
    case.setUp()
    try:
        path = case.source / case.schema
        target = path.read_bytes()
        previous = json.loads(target)
        previous["version"] = "definitions-1"
        kind = "BSD" if layer == "business" else "BD"
        del previous["relations"][kind]["parent"]
        path.write_text(json.dumps(previous))
        git(case.source, "commit", "-qa", "--amend", "--no-edit")
        config = case.cfg.read_text().split("BASELINE_COMMIT=")[0].replace("=application", f"={layer}")
        case.cfg.write_text(config + "BASELINE_COMMIT=" + git(case.source, "rev-parse", "HEAD") + "\n")
        path.write_bytes(target)
        git(case.source, "commit", "-qam", f"optional {kind}.parent")
        chapter = case.doc / "knowledge/business/chapters/a.md"
        chapter.write_text("## 订单域\n- 类型: BD\n- ID: LOCAL-A\n")
        if layer == "business":
            business_inputs(case, chapter, git)
        git(case.repo, "init", "-q")
        git(case.repo, "add", ".")
        git(case.repo, "commit", "-qm", "snapshot")
        out = case.repo.parent / "output"
        case.options.update(model_commit=git(case.source, "rev-parse", "HEAD"), mode="incremental", output=out)

        def preview():
            return upgrade.preview_library_upgrade(case.repo, **case.options)

        plan = preview()
        case.assertEqual(plan["route"], "compatible")
        case.assertIn("build_error", plan)
        for cmd in plan["build_plan"]["commands"]:
            case.assertEqual(chapters.main(cmd[2:]), 0)
        if layer == "business":
            before = case.snapshot()
            ready = preview()
            case.assertNotIn("build_error", ready)
            missing = dict(case.options, repositories={})
            case.assertIn("待核实", upgrade.preview_library_upgrade(case.repo, **missing)["build_error"])
            with case.assertRaisesRegex(ValueError, "计划已变化"):
                upgrade.apply_library_upgrade(case.repo, **missing,
                                              approve=upgrade.library_approval_digest(ready))
            case.assertEqual(case.snapshot(), before)
            applied = case.apply()
            upgrade.accept_library_upgrade(case.repo, approve=applied["accept_digest"])
            case.assertIn("MODEL_VERSION=definitions-2", case.cfg.read_text())
            print("PASS B08.2: pinned enterprise and bound source, approval guard, acceptance")
            return
        case.assertEqual(set(preview()["build_report"]),
                         {"templates.json", "index.json", "enterprise/knowledge/business/BD/LOCAL-A.md"})
        index = out / "index.json"
        original = index.read_bytes()
        index.write_text("{}")
        case.assertIn("build_error", preview())
        index.write_bytes(original)
        git(case.repo, "commit", "--allow-empty", "-qm", "later snapshot")
        case.assertIn("build_error", preview())
        case.assertEqual(chapters.main(preview()["build_plan"]["commands"][0][2:]), 0)
        applied = case.apply()
        index.write_text("{}")
        with case.assertRaises(ValueError):
            upgrade.accept_library_upgrade(case.repo, approve=applied["accept_digest"])
        case.assertIn("MODEL_VERSION=definitions-1", case.cfg.read_text())
        case.options["output"] = out.parent / "fresh"
        case.assertEqual(chapters.main(preview()["build_plan"]["commands"][0][2:]), 0)
        applied = case.apply()
        upgrade.accept_library_upgrade(case.repo, approve=applied["accept_digest"])
        case.assertIn("MODEL_VERSION=definitions-2", case.cfg.read_text())
        print("PASS 05+06+08: stale commit, changed index, rollback, acceptance")
    finally:
        case.doCleanups()


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture"]:
        exercise("business")
        exercise()
    else:
        aggregate()

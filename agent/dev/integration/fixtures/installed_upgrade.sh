#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../../../skills/agent-install/tests/test-lib.sh"
fixture_setup
# 按实际依赖复制隔离源，包测试不参与升级回滚样本。
roots=sdx/architecture,knowledge/instance/cli,agent-upgrade
"$TEST_PYTHON" -B - "$ROOT_DIR/agent" "$meta/agent" "$roots" <<'PY'
import shutil, sys
from pathlib import Path
import yaml

source, target = map(Path, sys.argv[1:3])
pending = [Path("skills" if name == "agent-upgrade" else "modules", name)
           for name in sys.argv[3].split(",")]
seen = set()
while pending:
    path = pending.pop()
    if path in seen:
        continue
    seen.add(path)
    root = source / path
    data = yaml.safe_load((root / "manifest.yaml").read_bytes())
    assert data["schema"] == 2, path
    pending.extend(Path("modules", name) for name in data.get("dependencies", {}))
    shutil.copytree(root, target / path, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
        "tests", "__pycache__", "*.pyc", ".DS_Store", ".pytest_cache"))
    # 先核实原包，再仅从精简副本的开发资源声明中移除 tests。
    dev = data["distribution"].get("dev", [])
    if "tests" in dev:
        if not (root / "tests").is_dir():
            raise FileNotFoundError(root / "tests")
        dev.remove("tests")
        (target / path / "manifest.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
PY
install_packages "$roots"
export HOME="$home" PYTHONPATH="" PYTHONDONTWRITEBYTECODE=1

# 以临时源提供两包新版制品，走已安装的升级入口和真实事务。
before="$(snapshot_tree "$store")"
"$TEST_PYTHON" -IB - "$store" "$meta" "$roots" <<'PY'
import contextlib, functools, io, json, runpy, sys
from pathlib import Path
from unittest.mock import patch
import yaml

store, meta = map(Path, sys.argv[1:3])
roots = sys.argv[3].split(",")
skill = store / "skills/agent-upgrade"
manifest = yaml.safe_load((skill / "manifest.yaml").read_bytes())
assert manifest["name"] == "agent-upgrade"
upgrade = runpy.run_path(str(skill / manifest["exports"]["cli"]))["main"]
from modules.platform.distribution.installation import Install, managed

targets = roots[:2]
expected = {}
for name in targets:
    relative = Path("modules", name, "manifest.yaml")
    path = meta / "agent" / relative
    data = yaml.safe_load(path.read_bytes())
    date, serial = data["version"].rsplit(".", 1)
    data["version"] = f"{date}.{int(serial) + 1}"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    expected[str(Path(".agents") / relative)] = path.read_bytes()

def provider(source):
    candidate = Install(store.parent, meta, tuple(roots)).source()
    lock = candidate.plan.lock
    assert lock["source"] == source
    context = {k: lock[k] for k in ("source", "platform", "snapshot")}
    return context, candidate.candidates, candidate.cli

args = ["--store", str(store.parent), "--source-kind", "repo", "--source", "local-source",
        "--packages", ",".join(targets)]
with contextlib.redirect_stdout(io.StringIO()) as output:
    assert upgrade(["preview", *args], official=provider) == 0
plan = json.loads(output.getvalue())
assert expected.keys() <= set(plan["files"])

written = set()
def interrupt(name):
    if name in expected:
        assert (store.parent / name).read_bytes() == expected[name]
        written.add(name)
        if written == expected.keys():
            raise OSError("第二包写入失败")

with patch.object(managed, "apply", functools.partial(managed.apply, checkpoint=interrupt)):
    with contextlib.redirect_stderr(io.StringIO()) as error:
        assert upgrade(["apply", *args, "--approve", plan["approval"]], official=provider) == 1
assert written == expected.keys() and "第二包写入失败" in error.getvalue(), error.getvalue()
PY
[[ "$(snapshot_tree "$store")" == "$before" ]] || fail "升级失败未恢复包、锁或归属"

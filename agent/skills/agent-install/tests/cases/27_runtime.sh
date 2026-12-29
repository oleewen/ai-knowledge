#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
# 原样取新版技能和模块清单，按实际依赖复制隔离源。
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
PY
# 安装时保留消费端已有的工作区配置。
mkdir -p "$store"
printf 'WORK_SPACE=%s\n' "$home" >"$store/configs"
install_packages "$roots"
[[ "$(cat "$store/configs")" == "WORK_SPACE=$home" ]]
[[ ! -e "$store/dev" && ! -e "$store/scripts" && ! -L "$store/scripts" ]]
"$BASH5" -ec 'source "$1"' bash "$store/modules/core/foundation/scripts/lib/docs-core.sh"
"$BASH5" "$store/modules/knowledge/instance/cli/scripts/validate-knowledge.sh" --help >/dev/null
reject preview --from "$meta"
broken="$meta/agent/modules/sdx/architecture/labels.py"
mv "$broken" "$fixture/labels"
reject preview --meta "$meta" --packages "$roots"
assert_contains labels "$log"
cmp "$fixture/labels" "$store/modules/sdx/architecture/labels.py"
echo 'def broken(:' >"$broken"
preview --meta "$meta" --packages "$roots"
reject apply --meta "$meta" --packages "$roots" --approve "$(approval)"
assert_contains 'integration 回归失败' "$log"
cp "$fixture/labels" "$broken"
echo 'if [[ ; then' >"$meta/agent/modules/core/foundation/scripts/lib/version.sh"
preview --meta "$meta" --packages "$roots"
reject apply --meta "$meta" --packages "$roots" --approve "$(approval)"
assert_contains 'full 回归失败' "$log"
cp "$ROOT_DIR/agent/modules/core/foundation/scripts/lib/version.sh" "$meta/agent/modules/core/foundation/scripts/lib/version.sh"

source "$meta/agent/modules/core/foundation/scripts/lib/runtime-paths.sh"
[[ "$(agent_foundation_scripts "$meta/agent")" == "$meta/agent/modules/core/foundation/scripts" ]] || fail "源码未解析到 foundation"

# 在独立消费仓执行安装后的命令，测试数据由既有知识样本生成。
export HOME="$home" PYTHONPATH="" PYTHONDONTWRITEBYTECODE=1
py="${TEST_PYTHON:-python3}"
validator="$store/modules/knowledge/instance/cli/scripts/validate-knowledge.sh"
federation="$store/modules/knowledge/federation"
for pair in consumer:business provider:system valid:enterprise; do
  name="${pair%:*}"
  repo="$home/$name"
  mkdir -p "$repo/docs"
  git init -q "$repo"
  git -C "$repo" remote add origin "https://github.com/test/$name.git"
  printf 'AGENT_ROOT=%s\nAGENT_DIR=.agents\nREPO_DIR=%s\nDOC_DIR=docs\nKNOWLEDGE_TYPE=%s\n' \
    "$home" "$name" "${pair#*:}" >"$repo/.docsconfig"
done
"$py" -B - "$ROOT_DIR/agent/dev/testing/knowledge-validation" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from validation_fixture import entity, v2_entity

def put(name, text):
    path = Path.home() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)

put("valid/docs/knowledge/business/VC-A/VC-A.md", entity())
put("provider/docs/knowledge-links.yaml", "links: []\n")
put("consumer/docs/knowledge-links.yaml", "links: []\n")
base = "provider/docs/knowledge/application/SYS-A/"
put(base + "SYS-A.md", entity("SYS-A", "SYS", "application", "system", "- implements_to: BU-A"))
put(base + "APP-SHOP/APP-SHOP.md", v2_entity("APP-SHOP", "APP", "application", "system"))
PY
cd "$home/valid"
for entry in "$meta/agent/modules/knowledge/instance/cli/scripts/validate-knowledge.sh" "$validator"; do
  rc=0
  "$BASH5" "$entry" --json >"$home/report" || rc=$?
  [[ "$rc" == 2 ]]
  "$py" -B -c 'import json,sys; s=json.load(sys.stdin)["summary"]; assert s["FAIL"] == 0 and s["PASS"] > 0 and s["UNVERIFIED"] == 2' <"$home/report"
done
printf '%s\n' --- 'invalid: [' --- >docs/knowledge/business/VC-A/VC-A.md
rc=0
"$BASH5" "$validator" --json >"$home/report" || rc=$?
[[ "$rc" == 1 ]]
cd "$home/provider"
[[ "$("$py" -B "$store/modules/sdx/architecture/labels.py" --docs-dir docs)" == shop ]] || fail "标签不匹配"
cd "$home/consumer"
before="$(shasum docs/knowledge-links.yaml)"
"$py" -B "$federation/federation-write.py" direct --dependency-add --target "$home/provider" --entity-id SYS-A --dry-run
[[ "$(shasum docs/knowledge-links.yaml)" == "$before" ]]
"$BASH5" "$federation/docs-link.sh" --link --target "$home/provider"
"$BASH5" "$federation/docs-link.sh" --check

# 以临时源提供两包新版制品，走已安装的升级入口和真实事务。
before="$(snapshot_tree "$store")"
"$py" -IB - "$store" "$meta" "$roots" <<'PY'
import contextlib, functools, io, json, runpy, sys
from pathlib import Path
from unittest.mock import patch
import yaml

store, meta = map(Path, sys.argv[1:3])
roots = sys.argv[3].split(",")
skill = store / "skills" / roots[2]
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
pass "隔离模块安装、导出检查、校验、标签、预览、链接与升级回退"

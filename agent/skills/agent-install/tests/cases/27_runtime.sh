#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
# 原样取新版模块清单，按实际依赖复制隔离源。
roots=sdx/architecture,knowledge/instance/cli
"$TEST_PYTHON" -B - "$ROOT_DIR/agent" "$meta/agent" "$roots" <<'PY'
import shlex, shutil, sys
from pathlib import Path
import yaml

source, target = map(Path, sys.argv[1:3])
pending = [Path("modules", name)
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
    # 隔离源只含运行时依赖，按原清单声明为模块生成导出路径测试。
    if "tests" in data["distribution"].get("dev", []):
        tests = target / path / "tests"
        tests.mkdir()
        checks = [f"test -e {shlex.quote(item)}" for item in data["exports"].values()]
        (tests / "test_exports.sh").write_text(
            'set -e\ncd "$(dirname "$0")/.."\n' + "\n".join(checks) + '\necho "exports OK"\n')
PY
# 安装时保留消费端已有的工作区配置。
mkdir -p "$store"
printf 'WORK_SPACE=%s\n' "$home" >"$store/configs"
install_packages "$roots"
[[ ! -e "$store/skills" || -z "$(ls -A "$store/skills")" ]] || fail "模块安装夹带技能"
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
for pair in modern-app:application modern-sys:system; do
  name="${pair%:*}"
  repo="$home/$name"
  mkdir -p "$repo/docs"
  git init -q "$repo"
  git -C "$repo" remote add origin "https://github.com/test/$name.git"
done
"$py" -B - "$store" "$home" <<'PY'
from pathlib import Path
import sys

import yaml

store, home = map(Path, sys.argv[1:3])
sys.path.insert(0, str(store))
from modules.knowledge.federation import migration, relationships

def modern(name, layer, identity):
    root = home / name / "docs"
    (root / "knowledge.yaml").write_text(
        yaml.safe_dump(dict(schemaVersion="1.0.0", id=identity,
                            name=name, layer=layer),
                       allow_unicode=True, sort_keys=False),
        encoding="utf-8")
    return root

app = modern("modern-app", "application",
             "KB-11111111-1111-4111-8111-111111111111")
system = modern("modern-sys", "system",
                "KB-22222222-2222-4222-8222-222222222222")
plan = relationships.preview(app, system)
assert plan["writes"] == ["child", "parent"], plan
relationships.apply(app, system, plan["approval"])
assert relationships.view(app)["parent_status"]["effective"] is True
assert relationships.view(system)["children_status"][0]["effective"] is True

legacy = migration.preview(home / "consumer/docs")
assert legacy["operation"] == "kb-migrate" and legacy["status"] == "ready", legacy
assert not (home / "consumer/docs/knowledge.yaml").exists()
PY

pass "隔离模块安装、导出检查、校验、标签、关系与迁移预览"

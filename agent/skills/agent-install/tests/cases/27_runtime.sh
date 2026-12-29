#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
# 使用真实模块及其导出，仅在临时源上将旧依赖格式改成夹具契约。
"$TEST_PYTHON" -B - "$ROOT_DIR/agent/modules" "$meta/agent/modules" <<'PY'
import json, shutil, sys
from pathlib import Path
import yaml

source, target = map(Path, sys.argv[1:])
pending = ["sdx/architecture", "knowledge/instance/cli", "platform/distribution/upgrade"]
seen = set()
while pending:
    name = pending.pop()
    if name in seen:
        continue
    seen.add(name)
    root = source / name
    data = yaml.safe_load((root / "manifest.yaml").read_bytes())
    pending.extend(data.get("dependencies", {}))
    dest = target / name
    shutil.copytree(root, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
        "tests", "__pycache__", "*.pyc", ".DS_Store", ".pytest_cache"))
    if data.get("schema") != 2:
        data = dict(schema=2, kind="module", name=name, contract="1.0.0", version="2026.1228.1",
                    exports=data["exports"], distribution=data["distribution"],
                    dependencies={dep: "[1.0.0, 2.0.0)" for dep in data.get("dependencies", {})})
        (dest / "manifest.yaml").write_text(json.dumps(data))
PY
roots=sdx/architecture,knowledge/instance/cli,platform/distribution/upgrade
# 消费端仍读取 WORK_SPACE，新安装器不再配置工作区。
mkdir -p "$store"
printf 'WORK_SPACE=%s\n' "$home" >"$store/configs"
install_packages "$roots"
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

mkdir -p plan/files target
for item in alpha beta; do
  echo old >"target/$item"
  echo new >"plan/files/$item"
  printf '%s\t%s\n' "$item" "$(shasum -a 256 "plan/files/$item" | cut -d ' ' -f1)" >>plan/order
done
echo old >target/manifest.lock
echo new >plan/manifest.lock
if DOCS_UPGRADE_INJECT=second-write "$BASH5" -c 'source "$1"; apply_package_switch target plan' \
  bash "$store/modules/platform/distribution/upgrade/cli/lib/apply.sh" 2>error.log; then
  fail "第二次写入故障未阻断"
fi
grep -q 第二包写入失败 error.log
for item in alpha beta manifest.lock; do [[ "$(cat "target/$item")" == old ]]; done
pass "隔离模块安装、导出检查、校验、标签、预览、链接与升级回退"

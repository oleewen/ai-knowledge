#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$fixture/cli"
echo 'name: tool' >"$fixture/cli/install.yaml"
for ide_name in cursor codex; do
  dir="$home/.$ide_name/cli/tool/.venv/bin"
  mkdir -p "$dir"
  echo original >"$dir/tool"
done
reject apply --scope=c --from "$fixture/cli" --agents=cursor,codex
reject apply --from "$fixture/cli"
assert_contains CLI "$log"
# 旧 pip 事务不再进入。使用 06 的真实双 IDE 激活、回退和外改用例验证继任实现。
cd "$ROOT_DIR"
"$TEST_PYTHON" -B -m pytest -p no:cacheprovider -q \
  agent/modules/platform/distribution/installation/tests/test_environment_api.py \
  -k 'shared_cli or cli_edit_immediately or cli_recreated or skill_cli_binding'
pass "拒绝旧 pip 安装，双 IDE 激活失败和外改保护回归通过"

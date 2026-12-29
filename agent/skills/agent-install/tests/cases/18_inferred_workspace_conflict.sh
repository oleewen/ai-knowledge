#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$store" "$home/project"
echo 'WORK_SPACE=/old' >"$store/configs"
echo 'WORK_SPACE=/new' >"$home/project/.docsconfig"
cd "$home/project"
for value in /old /new; do
  reject apply --meta "$meta" --workspace "$value"
  assert_contains workspace "$log"
done
install_packages demo
[[ "$(cat "$store/configs")" == WORK_SPACE=/old && "$(cat .docsconfig)" == WORK_SPACE=/new ]]
pass "冲突工作区不自动覆盖，旧显式切换参数拒绝"

#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$store" "$home/project"
echo 'AGENT_ROOT=~' >"$home/project/.docsconfig"
echo 'AGENT_DIR=.agents' >>"$home/project/.docsconfig"
echo 'WORK_SPACE=/old' >"$store/configs"
cd "$home/project"
preview --meta "$meta" --packages demo
assert_contains "$home" "$plan"
reject apply --meta "$meta" --packages demo --workspace /old
assert_contains workspace "$log"
pass "旧配置不能推断或覆盖显式目标"

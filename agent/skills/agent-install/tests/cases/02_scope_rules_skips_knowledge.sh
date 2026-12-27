#!/usr/bin/env bash
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
OUT_FILE="$FAKE_HOME/out.txt"

cleanup() {
  rm -rf "$FAKE_HOME"
}
trap cleanup EXIT

run_agent_install "$FAKE_HOME" --scope=m --packages core/engineering/contracts >"$OUT_FILE" 2>&1

assert_dir_not_exists "$FAKE_HOME/.agents/semantics"
assert_dir_not_exists "$FAKE_HOME/.agents/layouts"
assert_dir_not_exists "$FAKE_HOME/.agents/protocols"
assert_file_exists "$FAKE_HOME/.agents/modules/core/engineering/contracts/CONVENTIONS.md"

assert_dir_not_exists "$FAKE_HOME/.agents/skills"
pass "scope=m 安装 modules 契约，不安装 semantics/layouts/protocols"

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

run_agent_install "$FAKE_HOME" --scope=k >"$OUT_FILE" 2>&1

STORE="$FAKE_HOME/.agents"

assert_file_exists "$STORE/modules/knowledge/instance/contracts/identity.md"
assert_file_exists "$STORE/modules/knowledge/instance/contracts/storage.md"
assert_file_exists "$STORE/modules/knowledge/authoring/contracts/write-as-fact.md"
assert_dir_not_exists "$STORE/rules"
assert_dir_not_exists "$STORE/skills"
assert_dir_not_exists "$STORE/scripts"
assert_dir_not_exists "$STORE/semantics"
assert_dir_not_exists "$STORE/layouts"
assert_dir_not_exists "$STORE/protocols"

pass "scope=k 仅安装 modules 知识契约"

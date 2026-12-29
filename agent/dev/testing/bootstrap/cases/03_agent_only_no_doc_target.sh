#!/usr/bin/env bash
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
OUT_FILE="$FAKE_HOME/out.txt"
cleanup() { rm -rf "$FAKE_HOME"; }
trap cleanup EXIT
prepare_install "$FAKE_HOME"
BOOTSTRAP_SOURCE="$FAKE_HOME/source"
prepare_source "$BOOTSTRAP_SOURCE"

if run_docs_bootstrap_meta "$FAKE_HOME" --components=agent --agents=cursor --preview >"$OUT_FILE" 2>&1; then
  fail "IDE 不一致时不应通过预览"
fi
assert_contains '与 --agents=cursor 不一致' "$OUT_FILE"
assert_dir_not_exists "$FAKE_HOME/.agents"
run_docs_bootstrap "$FAKE_HOME" \
  --components=agent \
  --agents=codex \
  --agent-scope=home \
  >"$OUT_FILE" 2>&1

grep -q '执行 kb-install' "$OUT_FILE" && fail "agent-only 不应执行 kb-install"
grep -q '执行 agent-install' "$OUT_FILE" || fail "应执行 agent-install"

assert_dir_exists "$FAKE_HOME/.agents/skills"
assert_file_exists "$FAKE_HOME/.codex/skills/agent-install/SKILL.md"
assert_file_exists "$FAKE_HOME/.agents/manifest.lock"
assert_file_exists "$FAKE_HOME/.agents/.agent-install/environment.json"
[[ "$(find "$FAKE_HOME/.codex/skills" -mindepth 1 -maxdepth 1 | wc -l)" -eq 33 ]] || fail '默认技能数不符'
assert_dir_not_exists "$FAKE_HOME/workspaces/ai-knowledge"
pass "components=agent 无 doc-target 可装默认 Agent"

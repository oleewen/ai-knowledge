#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
excluded=(
  skills/demo/tests/cases/check.sh
  skills/demo/evals/evals.json
  skills/demo/agents/grader.md
  skills/demo/scripts/__pycache__/run.pyc
  skills/demo/scripts/run.pyc
  skills/demo/.pytest_cache/v/cache/nodeids
  skills/demo/nested/.hypothesis/examples/example
  skills/tests/run.sh
  skills/test-core.sh
  skills/.pytest_cache/v/cache/nodeids
  skills/.hypothesis/examples/example
  modules/.DS_Store
  skills/demo/.DS_Store
)
retained=(skills/demo/scripts/validate-output.sh skills/demo/agents/openai.yaml modules/runtime/lib/runtime.sh)
for item in "${excluded[@]}" "${retained[@]}"; do
  mkdir -p "$meta/agent/$(dirname "$item")"
  printf 'payload\n' >"$meta/agent/$item"
done
package module runtime '' lib/runtime.sh
echo 'test -f "$(dirname "$0")/../../SKILL.md" && echo OK' >"$demo/tests/cases/check.sh"
package skill demo runtime scripts/validate-output.sh agents/openai.yaml
install_packages demo
for item in "${excluded[@]}"; do assert_file_not_exists "$store/$item"; done
for item in "${retained[@]}"; do assert_file_exists "$store/$item"; done
mkdir -p "$ide/demo/tests"
echo private >"$ide/demo/tests/local"
install_packages demo
assert_contains private "$ide/demo/tests/local"
package skill demo '' tests
reject preview --meta "$meta" --packages demo
assert_contains tests "$log"
pass "研发资源不交付，错误纳入清单时拒绝，保留本地测试"

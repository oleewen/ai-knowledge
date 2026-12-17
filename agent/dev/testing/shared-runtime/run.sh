#!/usr/bin/env bash
set -euo pipefail
TEST_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT_ROOT="$(cd "$TEST_ROOT/../../.." && pwd)"
SCRIPTS_ROOT="$AGENT_ROOT/modules/core/foundation/scripts"
source "$TEST_ROOT/../test-core.sh"
CASES_TEXT="$(test_collect_case_scripts "$TEST_ROOT/cases")"
mapfile -t CASES <<<"$CASES_TEXT"
test_run_case_suite '共享运行契约测试' "${BASH:-bash}" "${CASES[@]}"

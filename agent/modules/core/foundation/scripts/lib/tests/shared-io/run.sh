#!/usr/bin/env bash
set -euo pipefail

TEST_ROOT="$(cd "$(dirname "$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "${BASH_SOURCE[0]}")")" && pwd)"
AGENT_ROOT="$(cd "$TEST_ROOT/../../../../../../.." && pwd)"
SCRIPTS_ROOT="$AGENT_ROOT/modules/core/foundation/scripts"
source "$AGENT_ROOT/dev/testing/test-core.sh"
mapfile -t CASES < <(test_collect_case_scripts "$TEST_ROOT/cases")
test_run_case_suite '共享 IO 与联邦清单测试' "${BASH:-bash}" "${CASES[@]}"

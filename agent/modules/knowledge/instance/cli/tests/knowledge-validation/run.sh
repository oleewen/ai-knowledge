#!/usr/bin/env bash
set -euo pipefail
TEST_ROOT="$(cd "$(dirname "$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "${BASH_SOURCE[0]}")")" && pwd)"
AGENT_ROOT="$(cd "$TEST_ROOT/../../../../../.." && pwd)"
INTEGRATION="$AGENT_ROOT/dev/testing/knowledge-validation"
source "$AGENT_ROOT/dev/testing/test-core.sh"
export PYTHONPATH="$INTEGRATION:$TEST_ROOT${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
export KNOWLEDGE_VALIDATION_BASH="${BASH}"
test_run_unittest_dir "$TEST_ROOT" 'test_*.py'
test_run_unittest_dir "$INTEGRATION" 'test_*.py'

#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
TEST_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_ROOT/../test-core.sh"
export PYTHONDONTWRITEBYTECODE=1
test_run_unittest_dir "$TEST_ROOT" 'test_*.py'

#!/usr/bin/env bash
# test-core.sh — 测试断言与用例运行入口（SSOT ∈ agent/dev/testing/）

if [[ -n "${_TEST_CORE_SH_LOADED:-}" ]]; then
  return 0 2>/dev/null || exit 0
fi
readonly _TEST_CORE_SH_LOADED=1

_TEST_CORE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../../modules/core/foundation/scripts/lib/path.sh
source "${_TEST_CORE_DIR}/../../modules/core/foundation/scripts/lib/path.sh"
# shellcheck source=lib/assertions.sh
source "${_TEST_CORE_DIR}/lib/assertions.sh"
# shellcheck source=lib/runner.sh
source "${_TEST_CORE_DIR}/lib/runner.sh"
# shellcheck source=env.sh
source "${_TEST_CORE_DIR}/env.sh"
if [[ -z "${BASH5:-}" ]]; then
  BASH5="$(env_select_bash5)" || test_fail "需要 Bash 5+"
fi
if [[ -z "${TEST_PYTHON:-}" ]]; then
  TEST_PYTHON="$(env_select_python)" || test_fail "需要 Python 3.10+"
fi
export BASH5 TEST_PYTHON
export KNOWLEDGE_PYTHON="${KNOWLEDGE_PYTHON:-$TEST_PYTHON}"
export PYTHON="${PYTHON:-$TEST_PYTHON}"
unset _TEST_CORE_DIR

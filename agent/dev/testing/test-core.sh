#!/usr/bin/env bash
# test-core.sh — 测试断言与用例运行入口（SSOT ∈ agent/dev/testing/）

if [[ -n "${_TEST_CORE_SH_LOADED:-}" ]]; then
  return 0 2>/dev/null || exit 0
fi
readonly _TEST_CORE_SH_LOADED=1

# 测试子进程不得继承外层 Git hook/worktree 的仓库定位与配置注入。
# 仅清理 Git 自身运行时变量；保留 GIT_REPO_URL / GIT_REF 等项目配置。
_test_core_strip_git_env() {
  local name
  for name in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR \
    GIT_CONFIG GIT_CONFIG_PARAMETERS GIT_CONFIG_COUNT \
    GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_AUTHOR_DATE \
    GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL GIT_COMMITTER_DATE \
    GIT_EDITOR GIT_SEQUENCE_EDITOR GIT_PREFIX GIT_PAGER GIT_EXTERNAL_DIFF \
    GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES; do
    unset "$name"
  done
  while IFS= read -r name; do
    [[ -n "$name" ]] && unset "$name"
  done < <(compgen -e | grep -E '^GIT_CONFIG_(KEY|VALUE)_[0-9]+$' || true)
}
_test_core_strip_git_env
unset -f _test_core_strip_git_env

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

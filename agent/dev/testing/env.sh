#!/usr/bin/env bash
# 仓库测试环境选择器。输出指定工具的绝对路径；只读探测，不安装依赖。

_env_git_common_dir() {
  local repo="${ROOT:-$(pwd)}" output
  output="$(
    GIT_CONFIG_COUNT=0     GIT_CONFIG_NOSYSTEM=1     GIT_CONFIG_GLOBAL=/dev/null     env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE -u GIT_COMMON_DIR       git -C "$repo" rev-parse --path-format=absolute --git-common-dir 2>/dev/null
  )" || return 1
  [[ -n "$output" && -d "$output" ]] || return 1
  printf '%s\n' "$output"
}

_env_python_roots() {
  local repo="${ROOT:-$(pwd)}" common
  printf '%s\n' "$repo"
  common="$(_env_git_common_dir)" || return 0
  if [[ "$(basename "$common")" == .git && -d "$common" ]]; then
    printf '%s\n' "$(dirname "$common")"
  fi
}

_env_candidates() {
  case "${1:-}" in
    bash)
      printf '%s\n' "${BASH5:-}" "${TEST_BASH5:-}" /opt/homebrew/bin/bash /usr/local/bin/bash "$(command -v bash 2>/dev/null || true)"
      ;;
    python)
      local root
      printf '%s\n' "${KNOWLEDGE_PYTHON:-}" "${TEST_PYTHON:-}"
      while IFS= read -r root; do
        [[ -n "$root" ]] || continue
        printf '%s\n' "$root/.venv/bin/python"
      done < <(_env_python_roots)
      printf '%s\n' /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13 "$(command -v python3 2>/dev/null || true)" /usr/bin/python3
      ;;
    *) return 1 ;;
  esac
}

env_select_bash5() {
  local candidate path
  while IFS= read -r candidate; do
    [[ -n "$candidate" ]] || continue
    path="$(command -v "$candidate" 2>/dev/null || true)"
    [[ -n "$path" && -x "$path" ]] || continue
    if "$path" -c '(( BASH_VERSINFO[0] >= 5 ))' >/dev/null 2>&1; then
      printf '%s\n' "$path"
      return 0
    fi
  done < <(_env_candidates bash)
  return 1
}

env_select_python() {
  local candidate path
  while IFS= read -r candidate; do
    [[ -n "$candidate" ]] || continue
    path="$(command -v "$candidate" 2>/dev/null || true)"
    [[ -n "$path" && -x "$path" ]] || continue
    if "$path" - "$@" <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 10) else 1)
PY
    then
      printf '%s\n' "$path"
      return 0
    fi
  done < <(_env_candidates python)
  return 1
}

env_require_python_module() {
  local python="$1" module="$2"
  "$python" - "$module" <<'PY' >/dev/null 2>&1
import importlib, sys
importlib.import_module(sys.argv[1])
PY
}

env_report() {
  local bash5 python missing=()
  bash5="$(env_select_bash5)" || { printf '[FAIL] Bash 5+\n' >&2; return 1; }
  python="$(env_select_python)" || { printf '[FAIL] Python 3.10+\n' >&2; return 1; }
  printf '[OK] Bash 5+: %s\n' "$bash5"
  printf '[OK] Python 3.10+: %s\n' "$python"
  for package in "${@:-}"; do
    [[ -n "$package" ]] || continue
    if env_require_python_module "$python" "$package"; then
      printf '[OK] Python module: %s\n' "$package"
    else
      missing+=("$package")
    fi
  done
  if ((${#missing[@]})); then
    printf '[FAIL] 缺少 Python 模块: %s\n' "${missing[*]}" >&2
    return 1
  fi
  return 0
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  set -euo pipefail
  case "${1:-}" in
    --bash) env_select_bash5 ;;
    --python) env_select_python ;;
    --doctor|"")
      [[ "${1:-}" != --doctor ]] || shift
      env_report "$@"
      ;;
    *) env_report "$@" ;;
  esac
fi

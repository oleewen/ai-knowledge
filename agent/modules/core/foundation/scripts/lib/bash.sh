#!/usr/bin/env bash
# lib/bash.sh — Bash 版本守卫与跨平台运行时探测；供脚本或共享库最早加载。

# BEGIN generated: runtime/bash.sh
if [[ -n "${_LIB_BASH_GUARD_LOADED:-}" ]]; then
  return 0 2>/dev/null || exit 0
fi
_LIB_BASH_GUARD_LOADED=1

MIN_BASH_VERSION=5

require_bash5() {
  if (( ${BASH_VERSINFO[0]:-0} < MIN_BASH_VERSION )); then
    printf '[FATAL] 需要 Bash %s+，当前版本: %s\n' "$MIN_BASH_VERSION" "$BASH_VERSION" >&2
    exit 1
  fi
}

# 解析 Python 3 可执行文件。优先 KNOWLEDGE_PYTHON、项目 .venv、常见 3.10+ 解释器，再 python3/python。
# stdout：可执行路径。失败返回 1。结果缓存在 _PYTHON3_CMD。
resolve_python3() {
  if [[ -n "${_PYTHON3_CMD:-}" ]]; then
    printf '%s\n' "$_PYTHON3_CMD"
    return 0
  fi

  local candidate='' ver
  local -a candidates=()
  [[ -n "${KNOWLEDGE_PYTHON:-}" ]] && candidates+=("$KNOWLEDGE_PYTHON")
  local here repo
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  repo="$here"
  while [[ -n "$repo" && "$repo" != "/" ]]; do
    [[ -x "$repo/.venv/bin/python" ]] && candidates+=("$repo/.venv/bin/python")
    repo="${repo%/*}"
  done
  [[ -x "$PWD/.venv/bin/python" ]] && candidates+=("$PWD/.venv/bin/python")
  candidates+=(/opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /usr/local/bin/python3)
  command -v python3 >/dev/null 2>&1 && candidates+=("$(command -v python3)")
  command -v python >/dev/null 2>&1 && candidates+=("$(command -v python)")

  for candidate in "${candidates[@]}"; do
    [[ -n "$candidate" && -x "$candidate" ]] || continue
    ver="$("$candidate" -c 'import sys; print(sys.version_info[0])' 2>/dev/null)" || continue
    [[ "$ver" == '3' ]] || continue
    _PYTHON3_CMD="$candidate"
    printf '%s\n' "$_PYTHON3_CMD"
    return 0
  done

  printf '[FATAL] 需要 Python 3（python3 或 python）\n' >&2
  return 1
}

# 以已解析的 Python 3 执行参数。若当前 shell 定义了 python3 函数（测试覆盖），优先调用该函数。
run_python() {
  if declare -F python3 >/dev/null 2>&1; then
    python3 "$@"
    return $?
  fi
  local py
  py="$(resolve_python3)" || return 1
  "$py" "$@"
}

# 探测 ln -s 是否产生真实软链（-L）。Windows Git Bash 无符号链接权限时常退化为复制。
# 成功缓存 _SYMLINK_SUPPORT_OK=1。失败打印指引并返回 1（不直接 exit，便于调用方处理）。
require_real_symlink_support() {
  if [[ "${_SYMLINK_SUPPORT_OK:-}" == 1 ]]; then
    return 0
  fi

  local parent tmp target link
  parent="${TMPDIR:-/tmp}"
  # 不依赖 PATH 中的 mktemp（agent-install 等测试会收窄 PATH）。
  tmp="${parent}/sdx-symlink-probe.$$.${RANDOM:-0}"
  if ! mkdir -p "$tmp" 2>/dev/null; then
    printf '[FATAL] 无法创建临时目录以探测软链\n' >&2
    return 1
  fi
  target="$tmp/target"
  link="$tmp/link"
  : >"$target"
  if ! ln -s "$target" "$link" 2>/dev/null || [[ ! -L "$link" ]]; then
    rm -rf "$tmp"
    printf '[FATAL] 当前环境无法创建真实软链。\n' >&2
    if [[ -n "${MSYSTEM:-}${MINGW_PREFIX:-}" ]] || [[ "$(uname -s 2>/dev/null || true)" == MINGW* ]] \
      || [[ "$(uname -s 2>/dev/null || true)" == MSYS* ]]; then
      printf 'Windows Git Bash：启用开发者模式或符号链接权限，并设置 git config core.symlinks true 后重试。\n' >&2
    fi
    return 1
  fi
  rm -rf "$tmp"
  _SYMLINK_SUPPORT_OK=1
  return 0
}

require_bash5
# END generated: runtime/bash.sh

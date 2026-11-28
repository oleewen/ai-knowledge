#!/usr/bin/env bash
#
# lib/path.sh — 路径原语 + nullglob / symlink 小工具
# 无加载哨兵：docs-core 重 source 时须刷新路径函数
#

# shellcheck source=bash.sh
source "${BASH_SOURCE[0]%/*}/bash.sh"

expand_tilde() {
  local p="${1:-}"
  if [[ "$p" == '~' ]]; then
    printf '%s\n' "${HOME:-}"
  elif [[ "$p" =~ ^~/ ]]; then
    printf '%s\n' "${HOME:-}/${p:2}"
  else
    printf '%s\n' "$p"
  fi
}

abs_path() {
  local p
  p="$(expand_tilde "${1:-}")"
  [[ -n "$p" ]] || return 1
  [[ "$p" == /* ]] || p="$PWD/$p"

  if [[ -d "$p" ]]; then
    (cd -P "$p" 2>/dev/null && pwd)
  else
    local dir base
    dir="$(dirname "$p")"
    base="$(basename "$p")"
    dir="$(cd -P "$dir" 2>/dev/null && pwd || printf '%s' "$dir")"
    printf '%s/%s\n' "$dir" "$base"
  fi
}

strip_trailing_slash() {
  local p="${1:-}"
  while [[ "$p" != '/' && "$p" == */ ]]; do
    p="${p%/}"
  done
  printf '%s\n' "$p"
}

# dirname 经 pwd -P 规范化；失败时前缀为空（与 test-core 软链断言一致）
path_canonical() {
  local p="${1:?}"
  printf '%s/%s' "$(cd "$(dirname "$p")" 2>/dev/null && pwd -P)" "$(basename "$p")"
}

# nameref 存档约定（由 enable 写入、restore 读取）：
#   1 = 调用前 nullglob 已开 → restore 保持开
#   0 = 调用前 nullglob 关闭 → restore 关掉
# 不可 readonly：path 随 docs-core 重 source 会再次赋值
_NULLGLOB_WAS_ON=1
_NULLGLOB_WAS_OFF=0

nullglob_enable() {
  local -n _save_ref="${1:?save_ref is required}"
  _save_ref=$_NULLGLOB_WAS_OFF
  shopt -q nullglob && _save_ref=$_NULLGLOB_WAS_ON
  shopt -s nullglob
}

nullglob_restore() {
  local -n _save_ref="${1:?save_ref is required}"
  if (( _save_ref == _NULLGLOB_WAS_ON )); then
    shopt -s nullglob
  else
    shopt -u nullglob
  fi
}

# 平台探测：Windows 的 Git Bash / MSYS / Cygwin 无法正常创建 POSIX 符号链接
# （ln -s 报 Operation not permitted），改用目录 junction + 文件硬链接。
is_windows_platform() {
  case "${OSTYPE:-}" in
    cygwin*|msys*|mingw*) return 0 ;;
  esac
  [[ "$(uname -s 2>/dev/null)" == MINGW* || "$(uname -s 2>/dev/null)" == MSYS* || "$(uname -s 2>/dev/null)" == CYGWIN* ]] && return 0
  return 1
}

# 将 MSYS 风格绝对路径（/c/...）转为 Windows 原生路径（C:\...）。
# 非 Windows 平台原样返回。可注入 WINDOWS_PATH_CONVERTER 便于测试。
to_native_path() {
  local p="${1:-}"
  if is_windows_platform; then
    local converter="${WINDOWS_PATH_CONVERTER:-cygpath}"
    if command -v "$converter" >/dev/null 2>&1; then
      "$converter" -w "$p" 2>/dev/null || printf '%s' "$p"
      return 0
    fi
  fi
  printf '%s' "$p"
}

# 跨平台创建指向 src 的链接 dst：
#   - 非 Windows：POSIX 符号链接 ln -s
#   - Windows：MSYS 的 winsymlinks:lnk 模式创建 .lnk 模拟符号链接，保留完整
#     -L / readlink / -ef 语义，无需管理员权限或开发者模式，也不依赖 cmd.exe。
#   - 若该模式不可用，回退到目录 junction（mklink /J）+ 文件硬链接（mklink /H）。
# 可注入 LINK_CREATOR 便于测试（签名：LINK_CREATOR kind src dst，kind=dir|file|symlink）。
platform_link_create() {
  local src="${1:?src is required}" dst="${2:?dst is required}"
  local creator="${LINK_CREATOR:-}"
  local kind=symlink

  if is_windows_platform; then
    [[ -d "$src" ]] && kind=dir || kind=file
  fi

  if [[ -n "$creator" ]]; then
    "$creator" "$kind" "$src" "$dst"
    return $?
  fi

  if ! is_windows_platform; then
    ln -s "$src" "$dst"
    return $?
  fi

  # 首选 MSYS 的 .lnk 符号链接模拟：语义与 POSIX 一致。
  # 注意必须显式覆盖 MSYS：环境常预设 winsymlinks:nativestrict（会报 Operation not permitted）。
  if MSYS="winsymlinks:lnk" ln -s "$src" "$dst" 2>/dev/null; then
    return 0
  fi

  # 回退：目录 junction / 文件硬链接（需要 cmd.exe）。
  local wsrc wdst out
  wsrc="$(to_native_path "$src")"
  wdst="$(to_native_path "$dst")"
  if [[ "$kind" == dir ]]; then
    out="$(cmd /c mklink /J "$wdst" "$wsrc" 2>&1)" || {
      printf '创建目录 junction 失败: %s → %s: %s\n' "$dst" "$src" "$out" >&2
      return 1
    }
  else
    out="$(cmd /c mklink /H "$wdst" "$wsrc" 2>&1)" || {
      printf '创建文件硬链接失败: %s → %s: %s\n' "$dst" "$src" "$out" >&2
      return 1
    }
  fi
  return 0
}

# 若 link 指向 expect 则成功。覆盖三种形态：
#   - POSIX 符号链接：readlink 精确等于 expect
#   - Windows 目录 junction：-L 为真且 readlink 等于 expect（Git Bash 下成立）
#   - Windows 文件硬链接：-L 为假，但 link 与 expect 为同一 inode（-ef）
symlink_points_to() {
  local link="${1:?link is required}"
  local expect="${2:?expect is required}"
  local actual

  # 同一实体（硬链接 / junction / 已物化的源软链）直接命中，且避免自循环误判。
  if [[ "$link" -ef "$expect" ]]; then
    return 0
  fi

  [[ -L "$link" ]] || return 1
  actual="$(readlink "$link" 2>/dev/null || true)"
  [[ -n "$actual" && "$actual" == "$expect" ]]
}

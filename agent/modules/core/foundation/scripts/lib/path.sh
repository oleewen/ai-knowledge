#!/usr/bin/env bash
#
# lib/path.sh — 路径原语 + nullglob / symlink 小工具
# 无加载哨兵：docs-core 重 source 时须刷新路径函数
#

# shellcheck source=bash.sh
source "${BASH_SOURCE[0]%/*}/bash.sh"

# BEGIN generated: filesystem/path.sh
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
#   - Windows：优先用原生 junction（目录）/ 硬链接（文件），因为原生 Windows 程序
#     （IDE、WorkBuddy 等）无法识别 MSYS 的 .lnk 模拟链接——它只是普通快捷方式文件。
#     junction / 硬链接是真正的 NTFS 重解析点，原生程序可见，且无需管理员权限。
#   - 回退：若 cmd.exe 不可用（如受限 shell 沙箱），退回 MSYS winsymlinks:lnk，
#     仅在 Git Bash 内部可见。此时对原生程序不可见，需另行转换为 junction。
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

  # Windows 首选：原生 junction（目录）/ 硬链接（文件），原生程序可见。
  local wsrc wdst out
  wsrc="$(to_native_path "$src")"
  wdst="$(to_native_path "$dst")"
  if [[ "$kind" == dir ]]; then
    out="$(cmd /c mklink /J "$wdst" "$wsrc" 2>&1)" && return 0
  else
    out="$(cmd /c mklink /H "$wdst" "$wsrc" 2>&1)" && return 0
  fi

  # 回退：MSYS 的 .lnk 符号链接模拟（仅 Git Bash 内部可见，原生程序不可见）。
  # 注意必须显式覆盖 MSYS：环境常预设 winsymlinks:nativestrict（会报 Operation not permitted）。
  if MSYS="winsymlinks:lnk" ln -s "$src" "$dst" 2>/dev/null; then
    printf '警告: 使用 .lnk 模拟链接（原生 Windows 程序不可见）: %s → %s\n' "$dst" "$src" >&2
    return 0
  fi

  printf '创建链接失败: %s → %s: %s\n' "$dst" "$src" "$out" >&2
  return 1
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
# END generated: filesystem/path.sh

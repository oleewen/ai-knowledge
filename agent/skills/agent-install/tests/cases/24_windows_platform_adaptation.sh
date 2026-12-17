#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

# 本用例验证跨平台链接原语：在 Windows 模拟下，目录/文件链接走 winsymlinks:lnk
# 或注入的 LINK_CREATOR，行为与 POSIX 一致；不依赖真实 Windows 环境。

PATH_LIB="$ROOT_DIR/agent/modules/core/foundation/scripts/lib/path.sh"

# 用注入的 creator 捕获 platform_link_create 的实际调用形态。
creator_log="/tmp/link-creator.$$"
: >"$creator_log"
trap 'command rm -f "$creator_log" 2>/dev/null || true' EXIT

capture_creator() {
  local kind="$1" src="$2" dst="$3"
  printf '%s|%s|%s\n' "$kind" "$src" "$dst" >>"$creator_log"
}

# 造一对真实的源目录与源文件，让 -d 判定生效。
FIXTURE="$(new_fake_home)"
trap 'command rm -rf "$FIXTURE" 2>/dev/null || true; command rm -f "$creator_log" 2>/dev/null || true' EXIT
mkdir -p "$FIXTURE/src/dir"
printf 'x\n' >"$FIXTURE/src/file.txt"

# 非 Windows 平台：kind 应为 symlink；Windows 平台：目录 dir / 文件 file。
if is_windows_platform; then
  expected_dir=dir
  expected_file=file
else
  expected_dir=symlink
  expected_file=symlink
fi

LINK_CREATOR=capture_creator platform_link_create "$FIXTURE/src/dir" "$FIXTURE/ide/dir"
LINK_CREATOR=capture_creator platform_link_create "$FIXTURE/src/file.txt" "$FIXTURE/ide/file.txt"

grep -Fq "$expected_dir|$FIXTURE/src/dir|$FIXTURE/ide/dir" "$creator_log" \
  || fail "目录链接形态不符（期望 $expected_dir）: $(cat "$creator_log")"
grep -Fq "$expected_file|$FIXTURE/src/file.txt|$FIXTURE/ide/file.txt" "$creator_log" \
  || fail "文件链接形态不符（期望 $expected_file）: $(cat "$creator_log")"

# symlink_points_to 对真实 POSIX 符号链接生效。
if ! is_windows_platform; then
  mkdir -p "$FIXTURE/ide"
  ln -s "$FIXTURE/src/dir" "$FIXTURE/ide/real"
  symlink_points_to "$FIXTURE/ide/real" "$FIXTURE/src/dir" || fail "symlink_points_to 未识别正确链接"
fi

pass "跨平台链接原语按平台选择正确形态"

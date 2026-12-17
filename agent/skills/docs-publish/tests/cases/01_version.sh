#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../.." && pwd)"
"$BASH" -c '
  set +e +u +o pipefail
  before_flags=$- before_options=$SHELLOPTS
  source "$1"
  [[ "$-" == "$before_flags" && "$SHELLOPTS" == "$before_options" ]]
' version-source "$ROOT/agent/modules/core/foundation/scripts/lib/version.sh"
source "$ROOT/agent/modules/core/foundation/scripts/lib/version.sh"
source "$ROOT/agent/dev/testing/test-core.sh"
[[ "$(version_normalize 26.10.20)" == 2026.10.20 ]]
[[ "$(version_normalize 2026.10.20)" == 2026.10.20 ]]
[[ "$(version_normalize 2026.1020.3)" == 2026.10.20 ]]
[[ "$(version_normalize 2026.1020.08)" == 2026.10.20 ]]
if version_normalize 26.13.01 >/dev/null 2>&1 || version_normalize 26.02.00 >/dev/null 2>&1; then
  fail '旧格式非法月份或日期必须拒绝'
fi
if version_normalize 2026.13.01 >/dev/null 2>&1 || version_normalize 2026.02.00 >/dev/null 2>&1; then
  fail '规范形非法月份或日期必须拒绝'
fi
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
for layer in application system solution company; do
  mkdir -p "$TMP/$layer"
  printf 'version: 2026.10.20\n' >"$TMP/$layer/DESIGN.md"
done
git -C "$TMP" init -q -b main
git -C "$TMP" config user.email test@example.com
git -C "$TMP" config user.name 'Version Test'
git -C "$TMP" add .
git -C "$TMP" commit -qm initial
if version_commit_sha "$TMP" 2026.10.20 >/dev/null 2>&1; then
  fail '缺失发布提交时 version_commit_sha 必须返回失败'
fi
git -C "$TMP" commit --allow-empty -qm 'docs-publish: version 2026.1020.08'
[[ "$(version_latest_from_log "$TMP")" == 2026.10.20 ]] || fail '历史 packed patch 须归一为 yyyy.MM.dd'
PADDED_SHA="$(git -C "$TMP" rev-parse HEAD)"
[[ "$(version_commit_sha "$TMP" 2026.10.20)" == "$PADDED_SHA" ]] || fail '规范日期须定位历史 packed 发布'
git -C "$TMP" commit --allow-empty -qm 'docs-publish: version 2026.10.20'
STANDARD_SHA="$(git -C "$TMP" rev-parse HEAD)"
[[ "$(version_commit_sha "$TMP" 2026.1020.08)" == "$STANDARD_SHA" ]] || fail '旧拼写查询须命中同日首项（日志序）'
git -C "$TMP" commit --allow-empty -qm 'docs-publish: version 2026.10.21'
HIGHER_SHA="$(git -C "$TMP" rev-parse HEAD)"
git -C "$TMP" commit --allow-empty -qm 'docs-publish: version 2026.10.19'
[[ "$(version_latest_from_log "$TMP")" == 2026.10.21 ]] || fail '最高版本按日期取，不取最后提交'
[[ "$(version_commit_sha "$TMP" "$(version_latest_from_log "$TMP")")" == "$HIGHER_SHA" ]] || fail '最高版本须定位对应快照'
for invalid in 2026.1301.0 garbage '2026.10.20 extra' 2026.13.01; do
  git -C "$TMP" commit --allow-empty -qm "docs-publish: version $invalid"
  if version_commit_sha "$TMP" "$invalid" >/dev/null 2>&1; then fail '非法版本不得匹配发布'; fi
done
[[ "$(version_latest_from_log "$TMP")" == 2026.10.21 ]] || fail '非法标记不得影响最高版本'
if version_commit_sha "$TMP" 2026.10.22 >/dev/null 2>&1; then fail '缺失版本必须返回失败'; fi
if version_commit_sha "$TMP" 2026.10.21 "$PADDED_SHA" >/dev/null 2>&1; then fail '指定历史外的版本不得命中'; fi
[[ "$(version_previous_distinct_commit_sha "$TMP" 2026.10.21)" == "$STANDARD_SHA" ]] \
  || fail '同版本重复发布应能定位上一个不同版本基线'

# 只替换被测函数的时钟输入，避免测试结果依赖执行当天。
VERSION_TEST_DAY=2026.10.20
date() {
  if [[ "$#" -eq 1 && "$1" == '+%Y.%m.%d' ]]; then
    printf '%s\n' "$VERSION_TEST_DAY"
  else
    command date "$@"
  fi
}
for layer in application system solution company; do printf 'version: 2026.10.20\n' >"$TMP/$layer/DESIGN.md"; done
[[ "$(version_next_from_files "$TMP"/*/DESIGN.md)" == 2026.10.20 ]] || fail '同日规范版本应允许继续发布'
VERSION_TEST_DAY=2026.10.21
[[ "$(version_next_from_files "$TMP"/*/DESIGN.md)" == 2026.10.21 ]] || fail '跨日应发当天'
VERSION_TEST_DAY=2026.10.19
if version_next_from_files "$TMP"/*/DESIGN.md >/dev/null 2>&1; then fail '未来版本不得回退'; fi
for layer in application system solution company; do printf 'version: 2026.1020.3\n' >"$TMP/$layer/DESIGN.md"; done
VERSION_TEST_DAY=2026.10.20
[[ "$(version_next_from_files "$TMP"/*/DESIGN.md)" == 2026.10.20 ]] || fail '旧 packed 同日可迁到规范形当天'
for layer in application system solution company; do printf 'version: 99.12.31\n' >"$TMP/$layer/DESIGN.md"; done
VERSION_TEST_DAY=2026.10.20
if version_next_from_files "$TMP"/*/DESIGN.md >/dev/null 2>&1; then fail '旧格式未来版本也须核实'; fi
pass '版本解析、同日重发与跨日发当天'

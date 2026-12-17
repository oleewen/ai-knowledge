#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../.." && pwd)"
source "$ROOT/agent/dev/testing/test-core.sh"
source "$ROOT/agent/modules/core/foundation/scripts/lib/version.sh"

BASH5="$(test_bash5_command)" || test_fail '需要 Bash 5+ 执行 publish fixture'
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

fixture="$TMP/fixture"
mkdir -p "$fixture/agent/skills/docs-publish/scripts" "$fixture/agent/scripts/lib"
cp "$ROOT/agent/skills/docs-publish/scripts/docs-publish.sh" "$fixture/agent/skills/docs-publish/scripts/"
cp "$ROOT/agent/modules/core/foundation/scripts/lib/version.sh" "$fixture/agent/scripts/lib/"
for layer in application system solution company; do
  mkdir -p "$fixture/$layer"
  printf 'version: 2026.01.01\n' >"$fixture/$layer/DESIGN.md"
done
printf 'initial\n' >"$fixture/TODO-LIST.md"
git -C "$fixture" init -q -b main
git -C "$fixture" config user.email test@example.com
git -C "$fixture" config user.name 'Docs Publish Test'
git -C "$fixture" add .
git -C "$fixture" commit -qm initial
git -C "$TMP" init -q --bare remote.git
git -C "$fixture" remote add origin "$TMP/remote.git"
git -C "$fixture" push -q -u origin main
git -C "$fixture" switch -q -c feature-work

script="$fixture/agent/skills/docs-publish/scripts/docs-publish.sh"
run_publish() { (cd "$fixture" && "$BASH5" "$script" "$@"); }
plan() { run_publish --dry-run | sed -n 's/^plan-id: //p'; }

first_plan="$(plan)"
[[ "$first_plan" =~ ^[a-f0-9]{64}$ ]] || test_fail '首次发布缺少 plan-id'
first_output="$(run_publish --publish --expect-plan "$first_plan" 2>&1)" \
  || test_fail "首次发布失败: $first_output"
version="$(sed -n 's/^version:[[:space:]]*//p' "$fixture/application/DESIGN.md" | head -1)"
branch="$(git -C "$fixture" branch --show-current)"
[[ "$branch" == "feature-$version" ]] || test_fail "首次发布后分支错误: $branch"

mkdir -p "$fixture/docs"
printf 'second release payload\n' >"$fixture/docs/republish.md"
git -C "$fixture" add docs/republish.md
git -C "$fixture" commit -qm 'content: second release payload'

second_plan="$(plan)" || test_fail '同版本存在其他文件变化时应允许再次发布'
[[ "$second_plan" =~ ^[a-f0-9]{64}$ ]] || test_fail '同版本重发缺少 plan-id'
second_output="$(run_publish --publish --expect-plan "$second_plan" 2>&1)" \
  || test_fail "同版本重发失败: $second_output"

[[ "$(git -C "$fixture" branch --show-current)" == "$branch" ]] \
  || test_fail '同版本重发后应复用原 feature 分支'
[[ "$(git -C "$fixture" rev-parse HEAD^)" == "$(git -C "$TMP/remote.git" rev-parse main^)" ]] \
  || test_fail '第二次发布应创建独立发布点'
git -C "$fixture" diff --quiet HEAD^ HEAD \
  || test_fail '同版本内容已提交时发布标记提交应为空'
[[ "$(git -C "$fixture" log -1 --format=%s)" == "docs-publish: version $version" ]] \
  || test_fail '同版本重发 subject 必须保持固定格式'
body="$(git -C "$fixture" log -1 --format=%B)"
assert_contains 'docs/republish.md' <(printf '%s\n' "$body")
[[ "$(git -C "$fixture" log --format=%s --grep="^docs-publish: version $version$" | wc -l | tr -d ' ')" == 2 ]] \
  || test_fail '同版本应留下两个发布提交'
for layer in application system solution company; do
  assert_contains "version: $version" "$fixture/$layer/DESIGN.md"
done

if run_publish --dry-run >"$TMP/no-change" 2>&1; then
  test_fail '没有其他文件变化时必须拒绝同版本重发'
fi
assert_contains '其他文件' "$TMP/no-change"

pass '同版本重复发布、空发布提交、分支复用与无变化阻断'

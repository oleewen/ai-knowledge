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
printf 'initial\n' >"$fixture/application/TODO-LIST.md"
git -C "$fixture" init -q -b main
git -C "$fixture" config user.email test@example.com
git -C "$fixture" config user.name 'Docs Publish Test'
git -C "$fixture" add .
git -C "$fixture" commit -qm initial
git -C "$TMP" init -q --bare remote.git
git -C "$fixture" remote add origin "$TMP/remote.git"
git -C "$fixture" push -q -u origin main
git -C "$fixture" switch -q -c feature-work
mkdir -p "$fixture/docs"
printf 'content change\n' >"$fixture/docs/content.md"
git -C "$fixture" add docs/content.md
git -C "$fixture" commit -qm 'content: add release payload'
printf 'follow-up\n' >>"$fixture/TODO-LIST.md"
printf 'follow-up\n' >>"$fixture/application/TODO-LIST.md"

plan="$(cd "$fixture" && "$BASH5" agent/skills/docs-publish/scripts/docs-publish.sh --dry-run | sed -n 's/^plan-id: //p')"
output="$(cd "$fixture" && "$BASH5" agent/skills/docs-publish/scripts/docs-publish.sh --publish --expect-plan "$plan" 2>&1)" \
  || test_fail "--publish fixture 失败: $output"
assert_contains 'Published ' <(printf '%s\n' "$output")

expected="$(date +%Y.%m.%d)"
for layer in application system solution company; do
  assert_contains "version: $expected" "$fixture/$layer/DESIGN.md"
done
subject="$(git -C "$fixture" log -1 --format=%s)"
[[ "$subject" == "docs-publish: version $expected" ]] \
  || test_fail "commit subject 错误: $subject"
body="$(git -C "$fixture" log -1 --format=%B)"
assert_contains "上一版本: 2026.01.01" <(printf '%s\n' "$body")
assert_contains "发布版本: $expected" <(printf '%s\n' "$body")
assert_contains '发布文件:' <(printf '%s\n' "$body")
assert_contains 'TODO-LIST.md' <(printf '%s\n' "$body")
assert_contains 'application/TODO-LIST.md' <(printf '%s\n' "$body")
[[ "$(version_latest_from_log "$fixture")" == "$expected" ]] \
  || test_fail '发布产物必须可被升级器识别版本'
[[ "$(version_commit_sha "$fixture" "$expected")" == "$(git -C "$fixture" rev-parse HEAD)" ]] \
  || test_fail '发布版本必须定位到实际发布提交'
git -C "$fixture" diff --quiet || test_fail '发布完成后工作树应干净'
[[ "$(git -C "$fixture" branch --show-current)" == "feature-$expected" ]] \
  || test_fail '发布后应切换到 feature-yyyy.MM.dd'
git --git-dir="$TMP/remote.git" show-ref --verify --quiet "refs/heads/main" \
  || test_fail '远端 main 不存在'
git --git-dir="$TMP/remote.git" show-ref --verify --quiet "refs/heads/feature-work" \
  || test_fail '远端 feature 分支不存在'

pass 'publish 提交流程、动态 commit body、远端快进与下一分支'

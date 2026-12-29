#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir -p "$demo/references"
echo runtime >"$demo/references/index.md"
package skill demo '' references/index.md
install_packages demo
pkg="$store/skills/demo"
for dir in "$pkg" "$pkg/references"; do
  echo private >"$dir/private.md"
  ln -s missing "$dir/private-link"
done
mkdir "$pkg/references/tests"
echo user >"$pkg/references/tests/unknown"
ln -s references/tests/unknown "$pkg/private-dev"
echo updated >"$demo/references/index.md"
install_packages demo
assert_contains updated "$pkg/references/index.md"
for dir in "$pkg" "$pkg/references"; do
  assert_contains private "$dir/private.md"
  [[ "$(readlink "$dir/private-link")" == missing ]]
done
assert_contains user "$pkg/private-dev"
echo outside >"$home/target"
ln -s "$home/target" "$pkg/references/new.md"
echo package >"$demo/references/new.md"
package skill demo '' references/index.md references/new.md
preview --meta "$meta" --packages demo
reject apply --meta "$meta" --packages demo --approve "$(approval)"
assert_contains outside "$home/target"
ln "$pkg/references/index.md" "$pkg/alias"
echo stale >"$pkg/alias"
package skill demo '' references/index.md
echo upstream >"$demo/references/index.md"
preview --meta "$meta" --packages demo
assert_contains '手改或未受管' "$plan"
reject apply --meta "$meta" --packages demo --approve "$(approval)"
assert_contains stale "$pkg/alias"
pass "重装保护私有文件、断链、同名外链及硬链接"

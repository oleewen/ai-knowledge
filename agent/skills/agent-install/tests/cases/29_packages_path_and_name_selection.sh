#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
mkdir "$fixture/demo"
cd "$fixture"
preview --meta "$meta" --packages demo
assert_contains .agents/skills/demo "$plan"
for token in ./demo ../demo "$demo" "$demo,demo" "$demo,$demo" "$meta/agent/skills" "$meta/agent"; do
  reject preview --meta "$meta" --packages "$token"
done
reject preview --from "$demo" --packages demo
reject preview --from agent-publish
reject preview --meta "$meta" --packages demo --packages=demo
assert_contains 重复 "$log"
pass "包名不受同名目录影响，路径、混用和重复选项拒绝"

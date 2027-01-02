#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
retained=(
  skills/demo/references/README.md
  skills/demo/nested/references/README.md
)
excluded=(
  skills/demo/README.md
  skills/demo/nested/readme.md
  skills/demo/only-lower/references/readme.md
  skills/demo/references/README
  skills/demo/reference/README.md
  skills/demo/references/nested/README.md
  skills/demo/tests/references/README.md
)
for item in "${retained[@]}" "${excluded[@]}"; do
  mkdir -p "$meta/agent/$(dirname "$item")"
  printf 'reference navigation\n' >"$meta/agent/$item"
done
cat >"$demo/tests/test_reference.sh" <<'TEST'
grep -Fx 'reference navigation' "$(dirname "$0")/references/README.md"
TEST
package skill demo '' references/README.md nested/references/README.md
for phase in fresh upgrade; do
  for item in "${retained[@]}"; do echo "$phase" >"$meta/agent/$item"; done
  install_packages demo
  for item in "${retained[@]}"; do assert_contains "$phase" "$store/$item"; done
  for item in "${excluded[@]}"; do assert_file_not_exists "$store/$item"; done
  assert_file_exists "$ide/demo/references/README.md"
done
pass "仅交付清单列出的两级引用索引，重装更新内容"

#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
new_scan_fixture
mkdir -p "$SCAN_REPO/.config" "$SCAN_REPO/.superpowers/specs"
printf '%s/%s\n' .superpowers sdd/run/snapshot.json > "$SCAN_REPO/.superpowers/specs/""internal.md"
run_scan_fixture
[[ "$SCAN_STATUS" -eq 0 ]] || fail '隐藏会话目录内部可互引'
printf '.config/\n' > "$SCAN_REPO/.gitignore"
printf '%s/%s\n' .superpowers specs/note.md > "$SCAN_REPO/.config/notes.md"
run_scan_fixture
[[ "$SCAN_STATUS" -eq 1 ]] || fail '隐藏或忽略的目录外引用不可漏检'
assert_contains '.config/notes.md:' "$SCAN_TMP/stderr"
pass '内部互引豁免，隐藏和忽略的外部正文仍检查'

mkdir -p "$SCAN_REPO/.sdd/""feature-topic"
printf '%s/%s\n' .sdd feature-topic/spec.md > "$SCAN_REPO/.sdd/""feature-topic/plan.md"
printf '%s\n' '.sdd/feature-<feature>/spec.md' > "$SCAN_REPO/.config/notes.md"
run_scan_fixture
[[ "$SCAN_STATUS" -eq 0 ]] || fail 'SDD 内部链接及目录模板应允许'
printf '%s/%s\n' .sdd feature-topic/spec.md > "$SCAN_REPO/.config/notes.md"
run_scan_fixture
[[ "$SCAN_STATUS" -eq 1 ]] || fail 'SDD 外部具体文件引用必须阻断'
assert_contains '.config/notes.md:' "$SCAN_TMP/stderr"
pass 'SDD 功能目录内部互引与外部隔离'

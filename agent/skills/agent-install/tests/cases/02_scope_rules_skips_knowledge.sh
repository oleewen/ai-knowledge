#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
name=core/engineering/contracts
package module "$name" '' CONVENTIONS.md
cp "$ROOT_DIR/agent/modules/$name/CONVENTIONS.md" "$meta/agent/modules/$name/"
install_packages "$name"
cmp "$ROOT_DIR/agent/modules/$name/CONVENTIONS.md" "$store/modules/$name/CONVENTIONS.md"
for dir in skills semantics layouts protocols modules/knowledge; do assert_dir_not_exists "$store/$dir"; done
pass "单装工程契约不带知识或技能"

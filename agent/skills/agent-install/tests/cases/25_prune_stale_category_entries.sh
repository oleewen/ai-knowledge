#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
package module dep
echo old >"$demo/old"
package skill demo dep old
package skill retained
install_packages demo,retained
assert_file_exists "$ide/demo/old"
assert_file_exists "$store/modules/dep/__init__.py"
echo private >"$ide/demo/local"
mkdir -p "$store/skills/third-party"
echo third >"$store/skills/third-party/SKILL.md"
package skill demo
install_packages demo
assert_contains '".agents/skills/demo/old": "remove"' "$plan"
assert_file_not_exists "$ide/demo/old"
assert_file_not_exists "$store/modules/dep/__init__.py"
assert_contains private "$ide/demo/local"
assert_contains third "$store/skills/third-party/SKILL.md"
assert_file_exists "$ide/retained/SKILL.md"
pass "清理撤出清单的受管文件及孤立依赖，保留未选根和私有资源"

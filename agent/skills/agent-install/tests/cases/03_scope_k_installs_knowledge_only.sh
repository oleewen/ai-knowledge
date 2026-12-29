#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
package module knowledge/ontology/model
package module knowledge/instance/identity knowledge/ontology/model
install_packages knowledge/instance/identity
assert_file_exists "$store/modules/knowledge/instance/identity/__init__.py"
assert_file_exists "$store/modules/knowledge/ontology/model/manifest.yaml"
for dir in modules/core rules skills scripts semantics layouts protocols; do assert_dir_not_exists "$store/$dir"; done
pass "知识模块只带模型依赖"

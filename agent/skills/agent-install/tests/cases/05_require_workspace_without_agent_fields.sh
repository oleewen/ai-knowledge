#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
echo 'DOC_DIR=docs' >"$home/.docsconfig"
cd "$home"
install_packages demo
[[ "$(cat .docsconfig)" == DOC_DIR=docs ]]
cmp <(echo 'WORK_SPACE=~') "$store/configs"
assert_file_exists "$ide/demo/SKILL.md"
pass "缺少 AGENT 字段仍可显式安装且不改工程配置"

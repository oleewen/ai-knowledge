#!/usr/bin/env bash
# 在临时 .agents 布局运行测试入口，验证脚本模块及测试路径不依赖仓库 agent/ 名称。
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT
INSTALL_AGENT="$TMP_DIR/.agents"
INSTALL_SKILL="$INSTALL_AGENT/skills/docs-upgrade"
mkdir -p "$INSTALL_SKILL/tests/cases" "$INSTALL_AGENT/dev/testing/lib"
# 元库无顶层 scripts/：物化 foundation → 安装树 scripts/
mkdir -p "$INSTALL_AGENT/scripts"
cp "$DOCS_UPGRADE_AGENT_DIR/modules/core/foundation/scripts/docs-core.sh" "$INSTALL_AGENT/scripts/"
cp -R "$DOCS_UPGRADE_AGENT_DIR/modules/core/foundation/scripts/lib" "$INSTALL_AGENT/scripts/lib"
if [[ -d "$DOCS_UPGRADE_AGENT_DIR/dev/tooling/tools" ]]; then
  mkdir -p "$INSTALL_AGENT/scripts/tools"
  cp -R "$DOCS_UPGRADE_AGENT_DIR/dev/tooling/tools/." "$INSTALL_AGENT/scripts/tools/"
fi
# 测试入口真源：test-core；scripts 薄包装依赖 foundation docs-core/lib
cp "$DOCS_UPGRADE_AGENT_DIR/dev/testing/"{test-core,env}.sh "$INSTALL_AGENT/dev/testing/"
cp "$DOCS_UPGRADE_AGENT_DIR/dev/testing/lib/"*.sh "$INSTALL_AGENT/dev/testing/lib/"
mkdir -p "$INSTALL_AGENT/modules/core/foundation/scripts"
cp "$DOCS_UPGRADE_AGENT_DIR/modules/core/foundation/scripts/docs-core.sh" \
  "$INSTALL_AGENT/modules/core/foundation/scripts/"
cp -R "$DOCS_UPGRADE_AGENT_DIR/modules/core/foundation/scripts/lib" \
  "$INSTALL_AGENT/modules/core/foundation/scripts/lib"
cp -R "$DOCS_UPGRADE_SKILL_DIR/scripts" "$INSTALL_SKILL/scripts"
cp -R "$TEST_DIR/../fixtures" "$INSTALL_SKILL/tests/fixtures"
cp "$TEST_DIR/../test-lib.sh" "$TEST_DIR/../test_run_cases.sh" "$INSTALL_SKILL/tests/"
cp "$TEST_DIR/01_apply_scaffold_rewrites_agent_paths.sh" "$TEST_DIR/04_no_path_scope_batches.sh" "$INSTALL_SKILL/tests/cases/"

# 子套件必须测试复制出来的入口，不能继承外层 override 绕回源码。
if ! (unset DOCS_UPGRADE_TEST_SCRIPT; "$BASH" "$INSTALL_SKILL/tests/test_run_cases.sh") >"$TMP_DIR/output" 2>&1; then
  cat "$TMP_DIR/output"
  fail '临时安装布局测试失败'
fi
assert_contains '总计: 2, 通过: 2, 失败: 0' "$TMP_DIR/output"
pass '临时 .agents 安装布局：脚本、模块、fixture 与测试入口均可运行'

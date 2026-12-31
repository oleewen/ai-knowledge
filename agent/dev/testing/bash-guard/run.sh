#!/usr/bin/env bash
set -euo pipefail

TEST_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
META_ROOT="$(cd "$TEST_ROOT/../../../.." && pwd)"
source "$META_ROOT/agent/dev/testing/test-core.sh"

LIB_SSOT="$META_ROOT/agent/modules/core/foundation/scripts/lib"
DOCS_CORE_SSOT="$META_ROOT/agent/modules/core/foundation/scripts/lib/docs-core.sh"

printf '== Bash 5+ 守卫 ==\n'

assert_file_exists "$LIB_SSOT/bash.sh"
assert_contains 'require_bash5' "$LIB_SSOT/bash.sh"

shell_files() {
  if [[ -e "$META_ROOT/.git" ]]; then
    git -C "$META_ROOT" ls-files -z '*.sh' '*.bash'
  else
    (cd "$META_ROOT" && find . -type f \( -name '*.sh' -o -name '*.bash' \) -print0)
  fi
}
shell_files | while IFS= read -r -d '' file; do
  [[ -f "$META_ROOT/$file" ]] || continue
  if [[ "$(head -n 1 "$META_ROOT/$file")" == '#!/bin/bash' ]]; then
    test_fail "禁止硬编码系统 Bash shebang: $file"
  fi
done

# 安装薄入口只转交 Python，系统 Bash 也必须能到达新版参数解析器。
installer="$META_ROOT/agent/skills/agent-install/scripts/agent-install.sh"
installer_bash="$BASH5"
if [[ -x /bin/bash ]]; then installer_bash=/bin/bash; fi
usage="$(AGENT_INSTALL_PYTHON="$TEST_PYTHON" "$installer_bash" "$installer" --help)"
[[ "$usage" == *'{preview,apply}'* && "$usage" == *'--approve'* ]] || test_fail "安装入口未转发新版帮助"

for file in \
  agent/modules/core/foundation/scripts/lib/agents.sh \
  agent/modules/core/foundation/scripts/lib/knowledge-links.sh \
  agent/modules/core/foundation/scripts/lib/path.sh \
  agent/modules/core/foundation/scripts/lib/slot-softlink.sh \
  agent/skills/agent-install/scripts/agent-config.sh \
  agent/modules/knowledge/federation/docs-link.sh \
  agent/modules/sdx/solution/src/sdx-solution/validate-solution.sh; do
  assert_contains 'bash.sh' "$META_ROOT/$file"
done

# 旧 docs-upgrade 已退出；共享 docs-core 仍须加载 Bash 守卫。
if [[ -e "$META_ROOT/agent/dev/tooling/upgrade-cli/docs-upgrade.sh" \
      || -e "$META_ROOT/agent/dev/tooling/tools/upgrade-compat.py" ]] ; then
  test_fail '旧知识库升级入口仍存在'
fi
assert_file_exists "$DOCS_CORE_SSOT"
assert_contains 'bash.sh' "$DOCS_CORE_SSOT"

printf '[OK] Bash 5+ 守卫检查通过\n'

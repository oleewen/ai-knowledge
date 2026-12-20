#!/usr/bin/env bash
set -euo pipefail

TEST_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
META_ROOT="$(cd "$TEST_ROOT/../../../.." && pwd)"
source "$META_ROOT/agent/dev/testing/test-core.sh"

LIB_SSOT="$META_ROOT/agent/modules/core/foundation/scripts/lib"
DOCS_CORE_SSOT="$META_ROOT/agent/modules/core/foundation/scripts/docs-core.sh"

printf '== Bash 5+ 守卫 ==\n'

assert_file_exists "$LIB_SSOT/bash.sh"
assert_contains 'require_bash5' "$LIB_SSOT/bash.sh"

while IFS= read -r file; do
  [[ -f "$file" ]] || continue
  if [[ "$(head -n 1 "$file")" == '#!/bin/bash' ]]; then
    test_fail "禁止硬编码系统 Bash shebang: $file"
  fi
done < <(git -C "$META_ROOT" ls-files '*.sh' '*.bash')

for file in \
  agent/modules/core/foundation/scripts/lib/agents.sh \
  agent/modules/core/foundation/scripts/lib/knowledge-links.sh \
  agent/modules/core/foundation/scripts/lib/path.sh \
  agent/modules/core/foundation/scripts/lib/slot-softlink.sh \
  agent/skills/agent-install/scripts/agent-config.sh \
  agent/skills/agent-install/scripts/agent-install.sh \
  agent/dev/tooling/tools/federation-link/docs-link.sh \
  agent/modules/sdx/solution/src/sdx-solution/validate-solution.sh; do
  assert_contains 'bash.sh' "$META_ROOT/$file"
done

# docs-upgrade 走 Python 公开 API；共享 docs-core 仍须加载 Bash 守卫。
upgrade="$META_ROOT/agent/dev/tooling/upgrade-cli/docs-upgrade.sh"
assert_contains 'docs-core.sh' "$META_ROOT/agent/modules/platform/distribution/upgrade/cli/docs-upgrade.sh"
assert_file_exists "$DOCS_CORE_SSOT"
assert_contains 'bash.sh' "$DOCS_CORE_SSOT"
if [[ -x /bin/bash ]] && (( $(/bin/bash -c 'printf "%s" "${BASH_VERSINFO[0]}"') < 5 )); then
  if guard_output="$(/bin/bash "$upgrade" --help 2>&1)"; then
    test_fail 'upgrade-cli 未拒绝 Bash 5 以下版本'
  fi
  [[ "$guard_output" == *'需要 Bash 5+'* ]] || test_fail "upgrade-cli 未通过版本守卫停止: $guard_output"
else
  printf '[SKIP] 无 /bin/bash 旧版本；已检查共享守卫加载链\n'
fi

printf '[OK] Bash 5+ 守卫检查通过\n'

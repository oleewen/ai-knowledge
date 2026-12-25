#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT/agent/dev/testing/test-core.sh"

printf '== 本地门禁 ==\n'
changed="$(git -C "$ROOT" diff --cached --name-only --diff-filter=ACMR 2>/dev/null || true)"
[[ -n "$changed" ]] || changed="$(git -C "$ROOT" diff --name-only --diff-filter=ACMR HEAD -- 2>/dev/null || true)"
if [[ -n "$changed" ]] && printf '%s\n' "$changed" | grep -Eq '(^|/)(agent/dev/testing/|agent/modules/sdx/|agent/dev/integration/)'; then
  printf '[INFO] 检测到测试/架构改动，执行本地门禁静态检查与当前 diff 回归\n'
fi
bash "$ROOT/agent/dev/testing/static-check.sh"
printf '[OK] 本地门禁基础检查通过\n'

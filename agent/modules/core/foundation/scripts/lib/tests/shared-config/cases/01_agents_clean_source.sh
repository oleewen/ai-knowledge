#!/usr/bin/env bash
set -euo pipefail

AGENT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../../../../.." && pwd)"
SCRIPTS_ROOT="$AGENT_ROOT/modules/core/foundation/scripts"
unset _LIB_DIR
source "$AGENT_ROOT/modules/core/foundation/scripts/lib/agents.sh"
[[ "$(agents_normalize 'codex,cursor,codex')" == 'codex cursor' ]]
[[ "$(agents_normalize all)" == 'cursor codex claude trae kiro workbuddy' ]]
agents_validate 'codex,cursor'
if agents_validate unknown; then exit 1; fi
printf 'PASS: agents 独立加载\n'

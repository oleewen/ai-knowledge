#!/usr/bin/env bash
set -euo pipefail
if (( BASH_VERSINFO[0] < 5 )) && [[ -n "${BASH_SOURCE[0]:-}" ]]; then
  for shell in /opt/homebrew/bin/bash /usr/local/bin/bash; do
    if [[ -x "$shell" && ! "$shell" -ef "$BASH" ]]; then
      exec "$shell" "${BASH_SOURCE[0]}" "$@"
    fi
  done
fi
export BOOTSTRAP_BASH="$BASH"
python="${AGENT_INSTALL_PYTHON:-${KNOWLEDGE_PYTHON:-python3}}"
root="$(cd "$(dirname "${BASH_SOURCE[0]:--}")" && pwd)"
if [[ -n "${BASH_SOURCE[0]:-}" && -f "$root/agent/bootstrap.py" ]]; then
  source "$root/agent/modules/core/foundation/scripts/lib/docsconfig.sh"
  export GIT_REPO_URL="$(docsconfig_bootstrap_get_repo_url)"
  export GIT_REF="$(docsconfig_bootstrap_get_ref)"
  python="${AGENT_INSTALL_PYTHON:-$(resolve_python3)}"
  exec "$python" -IB "$root/agent/bootstrap.py" "$@"
fi

# Standalone / piped launcher has no local Python entry yet.
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
ref="${GIT_REF:-HEAD}"
branch=()
if [[ "$ref" != HEAD ]]; then branch=(--branch "$ref"); fi
export GIT_REPO_URL="${GIT_REPO_URL:-https://github.com/oleewen/ai-knowledge.git}" GIT_REF="$ref"
git clone --quiet "${branch[@]}" -- "$GIT_REPO_URL" "$tmp/meta"
"$python" -IB "$tmp/meta/agent/bootstrap.py" "$@"

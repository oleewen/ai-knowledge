#!/usr/bin/env bash
# The domain command loads the bash.sh guard.
_fed_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)" || exit 2
if [[ ! -d "$_fed_root/modules" ]]; then
  _fed_root="$(dirname "$_fed_root")"
fi
source "$_fed_root/modules/knowledge/federation/link-maintenance.sh" "$@"

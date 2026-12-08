#!/usr/bin/env bash
# 验收：concept 数量、okf_version、无 legacy *-entities.md、INDEX-GUIDE 实体导航视角导航块
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../.." && pwd)"
BUNDLE_ROOT="$ROOT/application"
MIN_CONCEPTS=4

count="$(python3 - "$BUNDLE_ROOT" <<'PY'
import sys
from pathlib import Path

bundle_root = Path(sys.argv[1])
repo_root = bundle_root.parent
sys.path.insert(0, str(repo_root / "agent" / "skills" / "docs-okf" / "scripts"))
import okf_lib  # noqa: E402

n = 0
for path in okf_lib.scan_concepts(bundle_root):
    if path.name == "INDEX-GUIDE.md":
        continue
    meta, _ = okf_lib.parse_frontmatter(path.read_text(encoding="utf-8"))
    if meta.get("id"):
        n += 1
print(n)
PY
)"

if [[ "$count" -lt "$MIN_CONCEPTS" ]]; then
  echo "concept 文件（含 id）数量应 >= ${MIN_CONCEPTS}，实际: $count" >&2
  exit 1
fi

entities="$(find "$BUNDLE_ROOT/knowledge" -name '*-entities.md' 2>/dev/null || true)"
if [[ -n "$entities" ]]; then
  echo "application/knowledge 下不应存在 *-entities.md:" >&2
  echo "$entities" >&2
  exit 1
fi

ki="$BUNDLE_ROOT/INDEX-GUIDE.md"
[[ -f "$ki" ]] || {
  echo "缺少 INDEX-GUIDE.md: $ki" >&2
  exit 1
}

grep -q 'docs-build:entity-index:begin' "$ki" || {
  echo "INDEX-GUIDE.md 应含 docs-build 实体块" >&2
  exit 1
}

grep -q '### 视角入口' "$ki" || {
  echo "INDEX-GUIDE.md 实体导航应含视角入口" >&2
  exit 1
}

grep -q 'knowledge/business/README.md' "$ki" || {
  echo "INDEX-GUIDE.md 实体导航应链到各视角 README" >&2
  exit 1
}

echo "[OK] acceptance checklist (concepts=$count, no *-entities.md, INDEX-GUIDE nav block)"

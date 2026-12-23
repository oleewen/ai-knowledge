#!/usr/bin/env python3
"""docs-ontology 只读基线清单：文档、实体、层计数与 SHA-256。

零图查询依赖；实体识别兼容旧 9 字段与 Profile v2。用法错误退出码 3。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from ontology.status import EXIT_USAGE, ValidationStatus, exit_code

REPO_ROOT = (next((p for p in Path(__file__).resolve().parents if (p / 'agent' / 'modules').is_dir()), Path(__file__).resolve().parents[min(4, len(Path(__file__).resolve().parents)-1)]))
LAYERS = ("enterprise", "business", "system", "application")


class _UsageArgumentParser(argparse.ArgumentParser):
    """用法错误退出码 3（spec §8.2），区别于校验失败 1 与未运行 2。"""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, "%s: error: %s\n" % (self.prog, message))


def _read_frontmatter(raw: bytes) -> Optional[Dict[str, Any]]:
    text = raw.decode("utf-8", errors="replace")
    if not text.startswith("---"):
        return None
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, re.S)
    if not match:
        return None
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return None
    return data if isinstance(data, dict) else None


def _is_entity(fm: Optional[Dict[str, Any]]) -> bool:
    if not fm:
        return False
    ontology = fm.get("ontology")
    if isinstance(ontology, dict) and ontology.get("hierarchy") and ontology.get("id"):
        return True
    return bool(fm.get("hierarchy") and fm.get("id"))


def baseline_manifest(root: Path) -> Dict[str, Any]:
    """返回只读基线清单，键固定为 ``documents``、``entities``、``by_layer``、``sha256``。

    ``documents`` 统计四层 ``knowledge/**/*.md`` 全量；``entities`` 统计具备实体
    frontmatter（旧 ``id``+``hierarchy`` 或 v2 ``ontology.id``+``ontology.hierarchy``）
    的文件；``by_layer`` 按四层目录计数实体；``sha256`` 为排序实体路径与内容的确定性摘要。
    """
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError("基线根目录不存在: %s" % root)
    if not root.is_dir():
        raise NotADirectoryError("基线根目录不是目录: %s" % root)
    documents = 0
    entities = 0
    by_layer = {layer: 0 for layer in LAYERS}
    entity_entries: list = []

    for layer in LAYERS:
        layer_root = root / layer / "knowledge"
        if not layer_root.is_dir():
            continue
        for path in sorted(layer_root.rglob("*.md")):
            documents += 1
            raw = path.read_bytes()
            if _is_entity(_read_frontmatter(raw)):
                entities += 1
                by_layer[layer] += 1
                entity_entries.append((path.relative_to(root).as_posix(), raw))

    digest = hashlib.sha256()
    for rel, raw in sorted(entity_entries):
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(raw)
        digest.update(b"\0")

    return {
        "documents": documents,
        "entities": entities,
        "by_layer": by_layer,
        "sha256": digest.hexdigest(),
    }


def main(argv=None) -> int:
    parser = _UsageArgumentParser(
        description="输出 docs-ontology 只读基线清单（文档/实体/层/SHA-256）。"
    )
    parser.add_argument("--root", default=str(REPO_ROOT), help="仓库根目录")
    parser.add_argument("--json", action="store_true", help="输出单个 JSON 对象")
    args = parser.parse_args(argv)

    try:
        manifest = baseline_manifest(Path(args.root))
    except (OSError, UnicodeError) as exc:
        print(f"[ERROR] 无法生成基线清单: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if manifest["documents"] == 0 or manifest["entities"] == 0:
        status = ValidationStatus.NOT_RUN
        print(
            "[%s] 基线无发现: documents=%s, entities=%s"
            % (status.value, manifest["documents"], manifest["entities"]),
            file=sys.stderr,
        )
        return exit_code(status)
    if args.json:
        sys.stdout.write(json.dumps(manifest, ensure_ascii=False, sort_keys=True))
        sys.stdout.write("\n")
    else:
        for key in ("documents", "entities", "by_layer", "sha256"):
            sys.stdout.write("%s: %s\n" % (key, manifest[key]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

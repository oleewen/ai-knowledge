#!/usr/bin/env python3
"""OKF bundle 校验：frontmatter、id 唯一性与链接。

OKF v1 SSOT：agent/semantics/schema/okf.md
本脚本是 OKF 10 硬规则 R1~R10 的实现入口。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import okf_lib  # noqa: E402
import okf_cross_layer  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/tools"))
from knowledge_validation.core import validate, render

BUNDLE_LINK_RE = re.compile(r"\]\((/(?:knowledge|application)/[^)]+)\)")
MARKDOWN_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")

# 段标题提取正则（迁移期同时兼容旧英文 H1 与新中文 H2）
SECTION_HEADING_RE = re.compile(r"^(#{1,2})\s+(\S.*?)\s*$", re.MULTILINE)

# Cross-perspective 段内链接提取（与 BUNDLE_LINK_RE 不同：相对路径也校验）
SECTION_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


class Validator:
    def __init__(
        self,
        bundle_root: Path,
        bundle_name: str = "",
        repo_root: Optional[Path] = None,
    ) -> None:
        self.bundle_root = okf_lib.resolve_bundle_root(bundle_root)
        self.cross_layer_doc_root = (
            self.bundle_root.parent
            if self.bundle_root.name == "knowledge"
            else self.bundle_root
        )
        self.bundle_name = bundle_name  # 例 "system" / "company" / "application"
        self.repo_root = (
            repo_root.resolve()
            if repo_root is not None
            else self.bundle_root.parent
        )
        self.errors = 0
        self.warnings = 0
        # 全仓 id → file 索引（供 R6 id 重复与 R7 Cross-perspective 引用校验）
        self._id_index: Dict[str, List[str]] = {}
        # 缓存扫到的所有 .md 文件
        self._md_files: List[Path] = []
        # R10 layer_scope 与 bundle 名一致
        self._bundle_expected_layer_scope: Dict[str, str] = {
            "application": "application",
            "system": "system",
            "solution": "solution",
            "company": "company",
        }

    def error(self, msg: str) -> None:
        print(f"[ERROR] {msg}", file=sys.stderr)
        self.errors += 1

    def warn(self, msg: str) -> None:
        print(f"[WARN]  {msg}", file=sys.stderr)
        self.warnings += 1

    def relpath(self, path: Path) -> str:
        return path.resolve().relative_to(self.bundle_root).as_posix()

    def run(self) -> int:
        self._md_files = sorted(okf_lib.iter_bundle_markdown_files(self.bundle_root))

        # 第一轮：解析所有 frontmatter，构建 id 索引
        for path in self._md_files:
            relpath = self.relpath(path)
            text = path.read_text(encoding="utf-8")
            self._check_frontmatter(path, relpath, text)
            meta, _ = okf_lib.parse_frontmatter(text)
            id = meta.get("id")
            if id:
                self._id_index.setdefault(str(id), []).append(relpath)

        # 第二轮：id 唯一性 + 段结构 + 引用校验
        for id, paths in sorted(self._id_index.items()):
            if len(paths) > 1:
                self.error(
                    f"R6 id 重复: {id} -> {', '.join(paths)}"
                )

        for path in self._md_files:
            relpath = self.relpath(path)
            text = path.read_text(encoding="utf-8")
            meta, body = okf_lib.parse_frontmatter(text)
            if not meta:
                continue
            # 仅对 OKF concept（type 为 OKF 已知层级）做 4 段 + layer_scope 校验
            type_val = meta.get("type")
            if type_val is None or str(type_val).strip() == "":
                continue
            if str(type_val) not in okf_lib.HIERARCHY_TO_TYPE.values():
                continue
            self._check_sections(path, relpath, body)
            self._check_bundle_links(path, text)
            self._check_layer_scope(path, relpath, meta)

        for path in self._md_files:
            relpath = self.relpath(path)
            if not self._is_knowledge_path(relpath):
                continue
            text = path.read_text(encoding="utf-8")
            self._check_cross_layer_http(path, text)

        print("")
        print("=== OKF v1 校验结果 ===")
        print(f"bundle: {self.bundle_root}")
        print(f"扫到 .md 文件: {len(self._md_files)}")
        print(f"id 总数: {len(self._id_index)}")
        print(f"错误: {self.errors}  警告: {self.warnings}")
        if self.errors:
            print("校验失败，请修正后重跑。")
            return 1
        print("OKF v1 schema 验证通过。")
        return 0

    def _has_frontmatter(self, text: str) -> bool:
        return bool(okf_lib.FRONTMATTER_RE.match(text))

    def _check_frontmatter(self, path: Path, relpath: str, text: str) -> None:
        name = path.name
        has_fm = self._has_frontmatter(text)
        meta, _ = okf_lib.parse_frontmatter(text)

        if name in okf_lib.OKF_RESERVED_NAMES:
            if not has_fm:
                return
            self.warn(f"{relpath}: 保留文件不应含 frontmatter（OKF §6）")
            return

        if not has_fm:
            if name == "README.md":
                self.warn(f"{relpath}: 缺少 frontmatter")
            else:
                self.error(f"{relpath}: 缺少可解析 frontmatter")
            return

        # OKF v1 R1~R10 仅作用于声明自己是 OKF concept 的文件
        # 判定条件：type 字段为 OKF 层级英文名枚举（Business Domain / Product Module 等）
        # 业务架构类文件（type: Knowledge Index / Agent Index Guide / Contributing Guide 等）跳过
        type_val = meta.get("type")
        if type_val is None or str(type_val).strip() == "":
            return
        # 仅当 type 是 OKF 已知层级时，才进入 R1~R10 校验
        if str(type_val) not in okf_lib.HIERARCHY_TO_TYPE.values():
            return

        # R1 frontmatter 9 字段齐全
        missing = [f for f in okf_lib.REQUIRED_FRONTMATTER_FIELDS if f not in meta]
        if missing:
            self.error(
                f"R1 frontmatter 缺字段 {missing}: {relpath}"
            )

        # R2 perspective 合法枚举
        perspective = meta.get("perspective")
        if perspective is not None and str(perspective) not in okf_lib.VALID_PERSPECTIVES:
            self.error(
                f"R2 perspective 非法 {perspective!r}（合法: {sorted(okf_lib.VALID_PERSPECTIVES)}）: {relpath}"
            )

        # R3 type 与 hierarchy 一一对应
        hierarchy = meta.get("hierarchy")
        if hierarchy is not None:
            expected_type = okf_lib.hierarchy_to_type(str(hierarchy))
            if str(type_val) != expected_type:
                self.error(
                    f"R3 type 与 hierarchy 不一致: hierarchy={hierarchy} 应映射 type={expected_type}，"
                    f"实得 type={type_val}: {relpath}"
                )

        # R8 tags 必含 [<perspective>, <hierarchy>]
        tags = meta.get("tags")
        if tags is not None:
            tag_list = [str(t).strip() for t in (tags if isinstance(tags, list) else [tags])]
            perspective_s = str(perspective) if perspective is not None else None
            hierarchy_s = str(hierarchy) if hierarchy is not None else None
            if perspective_s and hierarchy_s:
                expected_prefix = [perspective_s, hierarchy_s]
                if not all(t in tag_list for t in expected_prefix):
                    self.error(
                        f"R8 tags 必含 {expected_prefix}，实得 {tag_list}: {relpath}"
                    )

        # R9 timestamp ISO8601。flat v1 必须 +08:00；展平的 Profile v2 遵循
        # schema.json 的 timezone_forms（Z 或 ±HH:MM）。
        timestamp = meta.get("timestamp")
        if timestamp is not None and str(timestamp) != "":
            is_profile_v2 = isinstance(meta.get("ontology"), dict)
            pattern = okf_lib.ISO8601_TZ_RE if is_profile_v2 else okf_lib.ISO8601_RE
            if not pattern.match(str(timestamp)):
                expected = (
                    "YYYY-MM-DDTHH:MM:SS（Z 或 ±HH:MM）"
                    if is_profile_v2
                    else "YYYY-MM-DDTHH:MM:SS+08:00"
                )
                self.error(
                    f"R9 timestamp 非 ISO8601（{expected}）: {timestamp!r} in {relpath}"
                )


    def _check_sections(self, path: Path, relpath: str, body: str) -> None:
        """R4 4 段齐全 + R5 段标题拼写精确。"""
        matches = SECTION_HEADING_RE.findall(body)
        normalized_headings = []
        for _, title in matches:
            normalized = okf_lib.normalize_section_heading(title)
            if normalized:
                normalized_headings.append(normalized)
        heading_set = set(normalized_headings)

        # R4
        missing_sections = [s for s in okf_lib.REQUIRED_SECTIONS if s not in heading_set]
        if missing_sections:
            self.error(
                f"R4 正文缺段 {missing_sections}: {relpath}"
            )

        # R5 段标题拼写精确（识别常见拼写错误）
        canonical = {s.lower().replace(" ", "-") for s in okf_lib.ALL_SECTION_TITLES}
        for _, title in matches:
            if okf_lib.normalize_section_heading(title) is not None:
                continue
            # 拼写相似度启发：完全小写、大小写混用、连字符替换为空格等
            normalized = title.strip().lower().replace(" ", "-")
            if normalized in canonical:
                self.error(
                    f"R5 段标题拼写错误: {title!r}: {relpath}"
                )

    def _check_layer_scope(self, path: Path, relpath: str, meta: Dict) -> None:
        """R10 layer_scope 与 bundle 名一致。"""
        layer_scope = meta.get("layer_scope")
        if layer_scope is None or str(layer_scope) == "":
            return
        layer_scope_s = str(layer_scope)
        if layer_scope_s not in okf_lib.VALID_LAYER_SCOPES:
            self.error(
                f"R10 layer_scope 非法 {layer_scope_s!r}（合法: {sorted(okf_lib.VALID_LAYER_SCOPES)}）: {relpath}"
            )
            return
        # 与 bundle 名一致（如 bundle=system ⇒ layer_scope 应为 system）
        if self.bundle_name and self.bundle_name in self._bundle_expected_layer_scope:
            expected = self._bundle_expected_layer_scope[self.bundle_name]
            if layer_scope_s != expected:
                self.error(
                    f"R10 layer_scope={layer_scope_s} 与 bundle={self.bundle_name} 不一致（应为 {expected}）: {relpath}"
                )

    def _is_knowledge_path(self, relpath: str) -> bool:
        return self.bundle_root.name == "knowledge" or relpath.startswith("knowledge/")

    def _resolve_bundle_target(self, link: str) -> Path:
        normalized = link.lstrip("/")
        if self.bundle_root.name == "knowledge" and normalized.startswith("knowledge/"):
            normalized = normalized[len("knowledge/"):]
        return self.bundle_root / normalized

    def _target_exists(self, target: Path) -> bool:
        return target.exists()

    def _absolute_bundle_link_exists(self, link: str) -> bool:
        """仅本 bundle；禁止向下游 bundle 回退。"""
        return self._target_exists(self._resolve_bundle_target(link))

    def _check_cross_layer_http(self, path: Path, text: str) -> None:
        relpath = self.relpath(path)
        if not self._is_knowledge_path(relpath):
            return
        for match in MARKDOWN_LINK_RE.finditer(text):
            href = match.group(1).strip()
            if not (href.startswith("http://") or href.startswith("https://")):
                continue
            err = okf_cross_layer.validate_http_href(self.cross_layer_doc_root, href)
            if err:
                self.error(f"{relpath}: {err}: {href}")

    def _check_bundle_links(self, path: Path, text: str) -> None:
        relpath = self.relpath(path)
        for match in BUNDLE_LINK_RE.finditer(text):
            link = match.group(1)
            if not self._absolute_bundle_link_exists(link):
                self.warn(f"{relpath}: 链接目标不存在 {link}")



def _repo_root() -> Path:
    return okf_lib.find_repo_root(Path(__file__).resolve())


def _knowledge_root(repo: Path, knowledge: str) -> Path:
    return okf_lib.resolve_bundle_root(repo / knowledge)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="OKF v1 bundle 校验")
    parser.add_argument(
        "--knowledge",
        required=True,
        help="知识库目录（相对仓库根，默认 {DOC_DIR}/knowledge）",
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="仓库根目录（默认：脚本上两级）",
    )
    parser.add_argument("--consumer-root",action="append",default=[])
    parser.add_argument("--layer", help="可选内部逻辑层覆盖；公开入口不暴露")
    args = parser.parse_args(argv)

    repo = Path(args.repo).absolute() if args.repo else _repo_root()
    try:
        knowledge_root = _knowledge_root(repo, args.knowledge)
    except ValueError as exc:
        parser.exit(1, f"error: {exc}\n")
    if not knowledge_root.is_dir():
        print(f"[ERROR] --knowledge 不存在: {knowledge_root}", file=sys.stderr)
        return 1

    print("=== OKF v1 bundle 校验 ===")
    print(f"仓库路径: {repo}")
    print(f"KNOWLEDGE_DIR:  {args.knowledge}")
    print(f"KNOWLEDGE_ROOT: {knowledge_root}")
    print("")

    knowledge_arg = args.knowledge.rstrip("/")
    knowledge_path = Path(knowledge_arg)
    if knowledge_path.name == "knowledge":
        bundle_arg = knowledge_path.parent.as_posix() or "."
        scopes = ("knowledge",)
    else:
        bundle_arg = knowledge_arg
        scopes = ()
    result = validate(
        repo,
        bundle_arg,
        args.layer,
        scopes=scopes,
        consumers=args.consumer_root,
    )
    print(render(result))
    return 1 if result['summary']['FAIL'] else 0


if __name__ == "__main__":
    raise SystemExit(main())

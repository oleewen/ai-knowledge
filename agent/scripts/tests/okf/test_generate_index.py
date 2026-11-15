#!/usr/bin/env python3
"""generate_index / generate_knowledge_index 单元测试。"""

from __future__ import annotations

import sys
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
# docs-build 为 INDEX-GUIDE 第四章视角导航块权威实现；docs-okf 脚本仅 generate_index / okf_lib
sys.path.insert(0, str(ROOT / "agent" / "skills" / "docs-okf" / "scripts"))
sys.path.insert(0, str(ROOT / "agent" / "skills" / "docs-build" / "scripts"))
import generate_index  # noqa: E402
import generate_knowledge_index  # noqa: E402
import okf_lib  # noqa: E402

assert hasattr(generate_knowledge_index, "render_knowledge_index"), (
    "须从 docs-build/scripts 加载 generate_knowledge_index"
)


def test_render_index_lists_concepts_and_subdirs():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        concept = root / "BD-EXAMPLE.md"
        concept.write_text(
            "---\n"
            "title: 示例业务域\n"
            "description: 演示用\n"
            "id: BD-EXAMPLE\n"
            "---\n"
            "# Body\n",
            encoding="utf-8",
        )
        sub = root / "BSD-EXAMPLE"
        sub.mkdir()
        (sub / "README.md").write_text(
            "---\ntype: Documentation\ntitle: BSD-EXAMPLE\n---\n# BSD-EXAMPLE\n\n子域描述\n",
            encoding="utf-8",
        )
        (sub / "BSD-EXAMPLE.md").write_text(
            "---\n"
            "title: 示例子域\n"
            "description: 子域描述\n"
            "id: BSD-EXAMPLE\n"
            "---\n",
            encoding="utf-8",
        )

        body = generate_index.render_index_body(root)
        assert "## 子目录" in body
        assert "## 目录文件" in body
        assert "## 阅读顺序" in body
        assert "## 关联索引" in body
        assert "* [示例业务域](BD-EXAMPLE.md) - 演示用" in body
        assert "* [BSD-EXAMPLE](BSD-EXAMPLE/README.md)" in body
        assert "子域描述" in body


def test_symlink_subdir_is_not_indexed():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        external = root / "external"
        external.mkdir()
        (external / "README.md").write_text("# External\n", encoding="utf-8")
        (root / "solution-slots").mkdir()
        (root / "solution-slots/index.md").write_text("# solution-slots\n", encoding="utf-8")
        (root / "solution-slots/solution-external").symlink_to(external, target_is_directory=True)
        body = generate_index.render_index_body(root / "solution-slots")
        assert "(solution-external/README.md)" not in body
        assert "solution-external/README.md" not in body


def test_preserve_bundle_root_okf_version():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        index_path = root / "index.md"
        index_path.write_text(
            '---\nokf_version: "0.1"\n---\n# Root\n',
            encoding="utf-8",
        )
        assert generate_index.write_index(root, root)
        written = index_path.read_text(encoding="utf-8")
        meta, body = okf_lib.parse_frontmatter(written)
        assert meta["okf_version"] == "0.1"
        assert body.lstrip().startswith("<!-- okf:begin -->")
        assert "# OKF 渐进披露" in body
        assert "## 子目录" in body
        assert "# Root" in body


def test_knowledge_index_nav_links():
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp)
        (bundle / "knowledge").mkdir(parents=True)
        rendered = generate_knowledge_index.render_knowledge_index(
            bundle, bundle="application"
        )
        assert "### 视角入口" in rendered
        assert "[业务](knowledge/business/README.md)" in rendered
        assert "[知识库总说明](knowledge/README.md)" in rendered
        assert "[目录索引](knowledge/index.md)" in rendered
        assert "### 统一表头规范" not in rendered
        assert "| BD |" not in rendered
        assert not rendered.startswith("---")


def test_patch_index_guide_chapter_four():
    existing = (
        "# G\n\n## 四、领域模型\n\nx\n\n### 4.5 视角导航\n\nold\n\n## 五、业务逻辑\n\ny\n"
    )
    block = (
        generate_knowledge_index.ENTITY_BEGIN
        + "\npatched-body\n"
        + generate_knowledge_index.ENTITY_END
        + "\n"
    )
    out = generate_knowledge_index.patch_index_guide(existing, block)
    assert generate_knowledge_index.ENTITY_BEGIN in out
    assert "patched-body" in out
    assert "## 五、业务逻辑" in out
    assert "old" not in out
    again = generate_knowledge_index.patch_index_guide(
        out, block.replace("patched-body", "second")
    )
    assert "second" in again
    assert again.count(generate_knowledge_index.ENTITY_BEGIN) == 1


def test_system_knowledge_index_scope_and_nav():
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp) / "system"
        (bundle / "knowledge").mkdir(parents=True)
        rendered = generate_knowledge_index.render_knowledge_index(
            bundle, bundle="system"
        )
        assert "SYS / BSD-L3 / BC / AGG / AB" in rendered
        assert "不在本层登记" not in rendered
        assert "见应用" not in rendered
        assert "BSD-L2 / PD / SYS / MDG" not in rendered
        assert "### 视角入口" in rendered
        assert "[技术](knowledge/technical/README.md)" in rendered
        assert "物化目录映射" not in rendered
        assert "SYS → APP → MS → API" not in rendered


def test_application_knowledge_index_scope_and_nav():
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp) / "application"
        (bundle / "knowledge").mkdir(parents=True)
        rendered = generate_knowledge_index.render_knowledge_index(
            bundle, bundle="application"
        )
        assert "API / TBL / MW / CMP" in rendered
        assert "见公司" not in rendered
        assert "见解决方案" not in rendered
        assert "见系统" not in rendered
        assert "PL/SLN** 见公司" not in rendered
        assert "### 视角入口" in rendered
        assert "[数据](knowledge/data/README.md)" in rendered
        assert "物化目录映射" not in rendered
        assert "| API-EXAMPLE |" not in rendered


def test_company_knowledge_index_scope_and_nav():
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp) / "company"
        (bundle / "knowledge").mkdir(parents=True)
        rendered = generate_knowledge_index.render_knowledge_index(
            bundle, bundle="company"
        )
        assert "VC / BD / BSD-L1 / CAP / BL / TPL" in rendered
        assert "### 视角入口" in rendered
        assert "无 SLN" not in rendered
        assert "无 API" not in rendered
        assert "SLN ∈ application" not in rendered


def test_patch_index_guide_legacy_markers():
    existing = (
        "# G\n\n## 四、\n\n"
        "<!-- docs-build:entity-index -->\nold\n<!-- /docs-build:entity-index -->\n\n"
        "## 五、\n"
    )
    block = (
        generate_knowledge_index.ENTITY_BEGIN
        + "\nnew-body\n"
        + generate_knowledge_index.ENTITY_END
        + "\n"
    )
    out = generate_knowledge_index.patch_index_guide(existing, block)
    assert generate_knowledge_index.ENTITY_BEGIN in out
    assert "new-body" in out
    assert "old" not in out
    assert generate_knowledge_index.ENTITY_BEGIN_LEGACY not in out


def test_solution_knowledge_index_scope_and_nav():
    with tempfile.TemporaryDirectory() as tmp:
        bundle = Path(tmp) / "solution"
        (bundle / "knowledge").mkdir(parents=True)
        rendered = generate_knowledge_index.render_knowledge_index(
            bundle, bundle="solution"
        )
        assert "SLN / PL / PD / BP / BSP / BSD-L2 / BS / MDG / TS" in rendered
        assert "不在本层登记" not in rendered
        assert "### 视角入口" in rendered
        assert "[应用](knowledge/application/README.md)" in rendered


def test_session_navigation_and_existing_index():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        container = root / "superpowers"
        draft = container / "plans"
        draft.mkdir(parents=True)
        (draft / "README.md").write_text("draft")
        assert "superpowers/" not in generate_index.render_index_body(root)
        assert container not in generate_index.collect_directories(root, None, True)
        assert generate_index.collect_directories(root, draft, False) == []
        assert not generate_index.write_index(draft, root)
        assert not (draft / "index.md").exists()
        manual = b"# Manual\r\n\r\nKeep all custom text.\r\n"
        (container / "index.md").write_bytes(manual)
        assert "superpowers/" "index.md" in generate_index.render_index_body(root)
        assert "plans/" not in generate_index.render_index_body(container)
        generate_index.write_index(container, root)
        assert (container / "index.md").read_bytes() == manual
        (container / "index.md").unlink()
        (container / "README.md").write_text("# Manual overview\n")
        generate_index.write_index(container, root)
        assert "plans/" not in (container / "index.md").read_text()
        assert (container / "README.md").read_text() == "# Manual overview\n"


def test_session_explicit_cli_rejected_without_writes():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        draft = root / "bundle/superpowers/" "specs/deep"
        draft.mkdir(parents=True)
        (root / ".docsconfig").write_text("DOC_DIR=bundle\n")
        script = ROOT / "agent/skills/docs-okf/scripts/generate_index.py"
        for target in ("bundle/superpowers", "bundle/superpowers/" "specs", "bundle/superpowers/" "specs/deep"):
            for flags in ([], ["--recursive"]):
                result = subprocess.run(
                    [sys.executable, str(script), "--bundle", "bundle", "--dir", target, *flags],
                    env=dict(os.environ, DOCS_OKF_REPO_ABS=str(root)),
                    capture_output=True, text=True,
                )
                assert result.returncode != 0, result.stdout + result.stderr
                assert not list(root.rglob("index.md"))
        real = root / "bundle/real"
        real.mkdir()
        alias = root / "bundle/alias/superpowers/" "specs"
        alias.parent.mkdir(parents=True)
        alias.symlink_to(real, target_is_directory=True)
        container_alias = root / "bundle/container-alias"
        container_alias.symlink_to(root / "bundle/superpowers", target_is_directory=True)
        for args in (("--bundle", "bundle", "--dir", str(alias)), ("--bundle", str(alias)),
                     ("--bundle", "bundle", "--dir", str(container_alias)),
                     ("--bundle", str(container_alias))):
            result = subprocess.run(
                [sys.executable, str(script), *args],
                env=dict(os.environ, DOCS_OKF_REPO_ABS=str(root)),
                capture_output=True, text=True,
            )
            assert result.returncode != 0, result.stdout + result.stderr
            assert not (real / "index.md").exists()


def main() -> None:
    tests = [
        test_session_navigation_and_existing_index,
        test_session_explicit_cli_rejected_without_writes,
        test_render_index_lists_concepts_and_subdirs,
        test_preserve_bundle_root_okf_version,
        test_symlink_subdir_is_not_indexed,
        test_knowledge_index_nav_links,
        test_patch_index_guide_chapter_four,
        test_system_knowledge_index_scope_and_nav,
        test_application_knowledge_index_scope_and_nav,
        test_company_knowledge_index_scope_and_nav,
        test_patch_index_guide_legacy_markers,
        test_solution_knowledge_index_scope_and_nav,
    ]
    for fn in tests:
        fn()
        print(f"PASS {fn.__name__}")
    print(f"\nAll {len(tests)} tests passed.")


if __name__ == "__main__":
    main()

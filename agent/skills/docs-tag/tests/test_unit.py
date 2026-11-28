#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""keyword_tag 单测"""

import subprocess
import sys
import os

# 将 scripts/ 目录加入 Python 路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

import pytest
from keyword_tag import (
    split_sections,
    extract_terms,
    get_section_content,
    content_for_keyword_match,
    resolve_link,
    is_table_data_row,
    extract_link_from_cell,
    add_check_mark,
    strip_check_mark,
    phase2,
    infer_knowledge_scan_dir,
    resolve_scan_dir,
    GENERIC_PROPER_NOUNS,
    is_business_preferred,
    candidate_sort_key,
    collect_candidates,
)

SCRIPT_PATH = os.path.join(os.path.dirname(__file__), '..', 'scripts', 'keyword_tag.py')


# ─────────────────────────────────────────────
# split_sections
# ─────────────────────────────────────────────

class TestSplitSections:
    def test_空字符串返回单个空节(self):
        # split_sections('') 的实际行为：返回一个 ('', '') 的节，而非空列表
        result = split_sections('')
        assert len(result) == 1
        heading, body = result[0]
        assert heading == ''
        assert body == ''

    def test_只有标题无正文(self):
        content = '# 标题一'
        result = split_sections(content)
        assert len(result) == 1
        heading, body = result[0]
        assert heading == '标题一'
        assert body == ''

    def test_多级标题嵌套(self):
        content = '# 一级标题\n一级正文\n## 二级标题\n二级正文'
        result = split_sections(content)
        assert len(result) == 2
        assert result[0][0] == '一级标题'
        assert '一级正文' in result[0][1]
        assert result[1][0] == '二级标题'
        assert '二级正文' in result[1][1]

    def test_无标题纯正文(self):
        content = '这是一段没有标题的正文内容'
        result = split_sections(content)
        assert len(result) == 1
        heading, body = result[0]
        assert heading == ''
        assert '这是一段没有标题的正文内容' in body


# ─────────────────────────────────────────────
# extract_terms
# ─────────────────────────────────────────────

class TestExtractTerms:
    def test_纯中文_2字边界(self):
        terms = extract_terms('计费')
        assert '计费' in terms

    def test_纯中文_8字边界(self):
        terms = extract_terms('费用类型定义规则')  # 8字
        assert '费用类型定义规则' in terms

    def test_纯英文_驼峰词(self):
        terms = extract_terms('PolicyType')
        assert 'PolicyType' in terms

    def test_纯英文_全大写缩写(self):
        terms = extract_terms('API')
        assert 'API' in terms

    def test_混合文本(self):
        terms = extract_terms('计费PolicyType费用')
        assert '计费' in terms
        assert 'PolicyType' in terms
        assert '费用' in terms

    def test_特殊字符不被提取(self):
        terms = extract_terms('!@#$%^&*()')
        assert terms == []

    def test_1字中文不被提取(self):
        terms = extract_terms('费')
        assert '费' not in terms

    def test_9字中文不被提取_超出8字上限(self):
        terms = extract_terms('费用类型定义规则集')  # 9字
        assert '费用类型定义规则集' not in terms


# ─────────────────────────────────────────────
# 通用专有名词过滤 / 业务术语优先
# ─────────────────────────────────────────────

class TestBusinessTermPreference:
    def test_通用专有名词常量含中间件与协议(self):
        for term in ('Kafka', 'Redis', 'HTTP', 'MySQL', 'Spring'):
            assert term in GENERIC_PROPER_NOUNS

    def test_通用专有名词常量含实体类型前缀(self):
        for term in ('APP', 'MS', 'API', 'BD', 'CAP', 'SYS', 'ENT', 'MW', 'CMP'):
            assert term in GENERIC_PROPER_NOUNS

    def test_含汉字视为业务优先(self):
        assert is_business_preferred('费用结算') is True
        assert is_business_preferred('Invoice') is False

    def test_排序键_汉字优先于英文同频(self):
        assert candidate_sort_key(('费用结算', 1)) < candidate_sort_key(('Invoice', 5))

    def test_collect_排除通用专有名词(self, tmp_path):
        target = tmp_path / 't.md'
        target.write_text('# o\n', encoding='utf-8')
        (tmp_path / 's.md').write_text('# 计费\n计费 Kafka 费用结算\n', encoding='utf-8')
        terms = [t for t, _ in collect_candidates(['计费'], str(tmp_path), str(target), 10)]
        assert 'Kafka' not in terms
        assert '费用结算' in terms


# ─────────────────────────────────────────────
# get_section_content
# ─────────────────────────────────────────────

class TestGetSectionContent:
    def test_文件不存在返回空字符串(self):
        result = get_section_content('/不存在的路径/文件.md', '')
        assert result == ''

    def test_无锚点返回全文(self, tmp_path):
        f = tmp_path / 'doc.md'
        f.write_text('# 标题\n正文内容', encoding='utf-8')
        result = get_section_content(str(f), '')
        assert '标题' in result
        assert '正文内容' in result

    def test_markdown锚点匹配_github规则删除全角括号(self, tmp_path):
        # GitHub 规则：全角括号删除，空格转 -
        f = tmp_path / 'doc.md'
        f.write_text('# 计费（规则）\n计费正文内容\n# 其他章节\n其他内容', encoding='utf-8')
        # 全角括号被删除后锚点为 "计费规则"
        result = get_section_content(str(f), '计费规则')
        assert '计费正文内容' in result
        assert '其他内容' not in result

    def test_html锚点匹配(self, tmp_path):
        f = tmp_path / 'doc.md'
        f.write_text(
            '<a id="billing-section"></a>\n计费章节内容\n# 其他\n其他内容',
            encoding='utf-8'
        )
        result = get_section_content(str(f), 'billing-section')
        assert '计费章节内容' in result
        assert '其他内容' not in result

    def test_锚点不存在返回空字符串(self, tmp_path):
        f = tmp_path / 'doc.md'
        f.write_text('# 存在的章节\n内容', encoding='utf-8')
        result = get_section_content(str(f), '不存在的锚点')
        assert result == ''


class TestContentForKeywordMatch:
    def test_去掉单行与多行HTML注释(self):
        raw = '正文计费\n<!-- 注释里也有计费 -->\n<!--\n多行\n计费\n-->\n尾部'
        assert '计费' in content_for_keyword_match(raw)
        assert content_for_keyword_match(raw).count('计费') == 1

    def test_仅注释含关键词时无匹配文本(self):
        raw = '<!-- 占位：计费规则 -->\n无关键词正文'
        assert '计费' not in content_for_keyword_match(raw)


class TestPhase2IgnoresComments:
    def test_关键词仅在HTML注释中不打勾(self, tmp_path):
        linked = tmp_path / 'section.md'
        linked.write_text(
            '# 章节\n\n<!-- 计费规则应写于此 -->\n\n正文无业务词。\n',
            encoding='utf-8',
        )
        overview = tmp_path / 'overview.md'
        overview.write_text(
            '# 概览\n\n| 主标题 | 副标题 |\n| --- | --- |\n'
            f'| A | [链](section.md) |\n\n'
            '## 附录\n\n### 文档关键词\n\n```yaml\nkeywords:\n- 计费\n```\n',
            encoding='utf-8',
        )
        phase2(str(overview))
        assert '✅' not in overview.read_text(encoding='utf-8')

    def test_正文含关键词仍打勾(self, tmp_path):
        linked = tmp_path / 'section.md'
        linked.write_text(
            '# 章节\n\n<!-- 注释 -->\n\n计费说明正文。\n',
            encoding='utf-8',
        )
        overview = tmp_path / 'overview.md'
        overview.write_text(
            '# 概览\n\n| 主标题 | 副标题 |\n| --- | --- |\n'
            f'| A | [链](section.md) |\n\n'
            '## 附录\n\n### 文档关键词\n\n```yaml\nkeywords:\n- 计费\n```\n',
            encoding='utf-8',
        )
        phase2(str(overview))
        assert '✅' in overview.read_text(encoding='utf-8')


# ─────────────────────────────────────────────
# resolve_link
# ─────────────────────────────────────────────

class TestResolveLink:
    def test_带锚点的相对路径(self):
        abs_path, anchor = resolve_link('subdir/doc.md#section', '/base/dir')
        assert anchor == 'section'
        assert abs_path.endswith(os.path.join('subdir', 'doc.md'))

    def test_无锚点的相对路径(self):
        abs_path, anchor = resolve_link('subdir/doc.md', '/base/dir')
        assert anchor == ''
        assert abs_path.endswith(os.path.join('subdir', 'doc.md'))

    def test_上级目录路径(self):
        abs_path, anchor = resolve_link('../other/doc.md#anchor', '/base/dir')
        assert anchor == 'anchor'
        # 路径应解析到上级目录
        assert 'other' in abs_path
        assert 'doc.md' in abs_path


# ─────────────────────────────────────────────
# is_table_data_row
# ─────────────────────────────────────────────

class TestIsTableDataRow:
    def test_表头行返回False(self):
        assert is_table_data_row('| 主标题 | 副标题 | 说明 |') is False

    def test_分隔行返回False(self):
        assert is_table_data_row('| --- | --- | --- |') is False

    def test_数据行返回True(self):
        assert is_table_data_row('| 内容 | [链接](url) | 说明 |') is True

    def test_非表格行返回False(self):
        assert is_table_data_row('这是普通文本行') is False


# ─────────────────────────────────────────────
# extract_link_from_cell
# ─────────────────────────────────────────────

class TestExtractLinkFromCell:
    def test_含markdown链接的单元格(self):
        result = extract_link_from_cell(' [文档标题](docs/file.md#section) ')
        assert result == 'docs/file.md#section'

    def test_不含链接的单元格返回None(self):
        result = extract_link_from_cell(' 普通文本内容 ')
        assert result is None

    def test_含多个链接返回第一个(self):
        result = extract_link_from_cell(' [第一](url1) [第二](url2) ')
        assert result == 'url1'


# ─────────────────────────────────────────────
# add_check_mark / strip_check_mark
# ─────────────────────────────────────────────

class TestCheckMark:
    def test_无标记行_add_check_mark追加标记(self):
        line = '| 主标题 | [副标题](doc.md) | 说明 |'
        result = add_check_mark(line)
        assert '✅' in result

    def test_已有标记行_strip_check_mark移除标记(self):
        line = '| 主标题 | [副标题](doc.md) ✅ | 说明 |'
        result = strip_check_mark(line)
        assert '✅' not in result

    def test_strip后再add结果幂等_只有一个标记(self):
        line = '| 主标题 | [副标题](doc.md) ✅ | 说明 |'
        stripped = strip_check_mark(line)
        added = add_check_mark(stripped)
        assert added.count('✅') == 1


# ─────────────────────────────────────────────
# scan-dir 推断
# ─────────────────────────────────────────────

class TestResolveScanDir:
    def test_推断系统层(self, tmp_path):
        overview = tmp_path / 'system' / 'knowledge' / 'overview' / 'billing-overview.md'
        overview.parent.mkdir(parents=True)
        overview.write_text('# x', encoding='utf-8')
        got = infer_knowledge_scan_dir(str(overview))
        assert got.endswith(os.path.join('system', 'knowledge') + os.sep)
        assert resolve_scan_dir(None, str(overview)) == got

    def test_推断解决方案层(self, tmp_path):
        overview = tmp_path / 'solution' / 'knowledge' / 'overview' / 'x-overview.md'
        overview.parent.mkdir(parents=True)
        overview.write_text('# x', encoding='utf-8')
        got = infer_knowledge_scan_dir(str(overview))
        assert 'solution' in got and got.endswith('knowledge' + os.sep)

    def test_推断公司层(self, tmp_path):
        overview = tmp_path / 'company' / 'knowledge' / 'overview' / 'c-overview.md'
        overview.parent.mkdir(parents=True)
        overview.write_text('# x', encoding='utf-8')
        got = infer_knowledge_scan_dir(str(overview))
        assert 'company' in got and got.endswith('knowledge' + os.sep)

    def test_推断应用层(self, tmp_path):
        overview = tmp_path / 'application' / 'knowledge' / 'overview' / 'a-overview.md'
        overview.parent.mkdir(parents=True)
        overview.write_text('# x', encoding='utf-8')
        got = infer_knowledge_scan_dir(str(overview))
        assert 'application' in got and got.endswith('knowledge' + os.sep)
        assert resolve_scan_dir(None, str(overview)) == got

    def test_显式scan_dir优先(self, tmp_path):
        overview = tmp_path / 'company' / 'knowledge' / 'overview' / 'c-overview.md'
        overview.parent.mkdir(parents=True)
        overview.write_text('# x', encoding='utf-8')
        got = resolve_scan_dir('other/knowledge', str(overview))
        assert got == 'other/knowledge' + os.sep


# ─────────────────────────────────────────────
# 错误处理路径（subprocess 调用脚本验证退出码）
# ─────────────────────────────────────────────

class TestErrorHandling:
    def test_file不存在_非零退出(self, tmp_path):
        result = subprocess.run(
            [sys.executable, SCRIPT_PATH,
             '--file', str(tmp_path / '不存在.md'),
             '--phase', '2'],
            capture_output=True
        )
        assert result.returncode != 0

    def test_phase_1scan_缺keywords_非零退出(self, tmp_path):
        f = tmp_path / 'test.md'
        f.write_text('# 测试', encoding='utf-8')
        result = subprocess.run(
            [sys.executable, SCRIPT_PATH,
             '--file', str(f),
             '--phase', '1-scan'],
            capture_output=True
        )
        assert result.returncode != 0

    def test_phase_1write_缺selected与ignored_非零退出(self, tmp_path):
        f = tmp_path / 'test.md'
        f.write_text('# 测试', encoding='utf-8')
        result = subprocess.run(
            [sys.executable, SCRIPT_PATH,
             '--file', str(f),
             '--phase', '1-write',
             '--keywords', '计费'],
            capture_output=True
        )
        assert result.returncode != 0

    def test_phase_1write_仅ignored可成功(self, tmp_path):
        f = tmp_path / 'test.md'
        f.write_text('# 测试\n', encoding='utf-8')
        result = subprocess.run(
            [sys.executable, SCRIPT_PATH,
             '--file', str(f),
             '--phase', '1-write',
             '--keywords', '计费',
             '--ignored', '噪音'],
            capture_output=True, text=True
        )
        assert result.returncode == 0, result.stderr
        from keyword_tag import read_ignores_from_file, read_tags_from_file
        assert read_tags_from_file(str(f)) == []
        assert read_ignores_from_file(str(f)) == ['噪音']

    def test_top_n为0_非零退出(self, tmp_path):
        f = tmp_path / 'test.md'
        f.write_text('# 测试', encoding='utf-8')
        result = subprocess.run(
            [sys.executable, SCRIPT_PATH,
             '--file', str(f),
             '--phase', '1-scan',
             '--keywords', '计费',
             '--top-n', '0'],
            capture_output=True
        )
        assert result.returncode != 0

    def test_scan_dir不存在_非零退出(self, tmp_path):
        f = tmp_path / 'test.md'
        f.write_text('# 测试', encoding='utf-8')
        result = subprocess.run(
            [sys.executable, SCRIPT_PATH,
             '--file', str(f),
             '--phase', '1-scan',
             '--keywords', '计费',
             '--scan-dir', str(tmp_path / '不存在目录')],
            capture_output=True
        )
        assert result.returncode != 0

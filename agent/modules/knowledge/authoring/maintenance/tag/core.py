# -*- coding: utf-8 -*-
"""候选排序、关键词附录、表行标记与架构摘录。

扫描只读。写入函数由技能适配器按阶段分别调用，本模块不提供终端交互。
"""

import re
import os
import sys
import json
import urllib.parse
from collections import Counter

PERSPECTIVE_ORDER = (
    '业务架构', '产品架构', '应用架构', '技术架构', '数据架构',
)
_PERSPECTIVE_ALT = '|'.join(re.escape(p) for p in PERSPECTIVE_ORDER)
PERSPECTIVE_H2_RE = re.compile(
    rf'^##\s+\[({_PERSPECTIVE_ALT})\]\([^)]+\)\s*$'
)
EXCERPT_HEADING = '架构摘录'
EXCERPT_EMPTY_ROW = '| <!-- excerpt:empty --> | | |'
KEYWORD_BLOCK_RE = re.compile(
    r'^###[ \t]+文档关键词[ \t]*\n\s*```yaml[ \t]*\n'
    r'keywords:[ \t]*\n(?P<keywords>(?:[ \t]*-[ \t]+[^\n]+\n)*)'
    r'(?:ignores:[ \t]*\n(?P<ignores>(?:[ \t]*-[ \t]+[^\n]+\n)*))?'
    r'\s*```[^\S\n]*\n?',
    re.MULTILINE,
)
LEGACY_TAGS_RE = re.compile(r'<!--\s*spec-tags\s*\nkeywords:.*?-->', re.DOTALL)
APPENDIX_RE = re.compile(r'^##[ \t]+附录[ \t]*\n.*?(?=^##[ \t]+|\Z)', re.MULTILINE | re.DOTALL)



def infer_knowledge_scan_dir(overview_file):
    """从任意 {DOC_DIR}/knowledge/overview/ 推断同库扫描根。"""
    abs_dir = os.path.abspath(os.path.dirname(overview_file))
    if os.path.basename(abs_dir) != 'overview':
        return None
    knowledge_dir = os.path.dirname(abs_dir)
    if os.path.basename(knowledge_dir) != 'knowledge':
        return None
    return knowledge_dir + os.sep


def resolve_scan_dir(scan_dir, overview_file):
    """显式路径优先；无法推断时拒绝扫描其他知识库。"""
    if scan_dir:
        if not scan_dir.endswith(('/', '\\')):
            scan_dir = scan_dir + os.sep
        return scan_dir
    inferred = infer_knowledge_scan_dir(overview_file)
    if inferred:
        return inferred
    raise ValueError('无法推断扫描目录，请提供 --scan-dir')


# ─────────────────────────────────────────────
# 第一阶段：候选词提取（上下文共现算法）
# ─────────────────────────────────────────────

def split_sections(content):
    """按 # 标题切 [(heading, body), …]"""
    sections = []
    lines = content.split('\n')
    current_heading = ''
    current_body = []

    for line in lines:
        h_match = re.match(r'^#{1,6}\s+(.+)', line)
        if h_match:
            if current_heading or current_body:
                sections.append((current_heading, '\n'.join(current_body)))
            current_heading = h_match.group(1).strip()
            current_body = []
        else:
            current_body.append(line)

    if current_heading or current_body:
        sections.append((current_heading, '\n'.join(current_body)))

    return sections


def extract_terms(text):
    """从文本中提取中文词组（2-8字）和英文术语"""
    terms = []
    # 中文词组：2~8个连续汉字
    terms += re.findall(r'[\u4e00-\u9fff]{2,8}', text)
    # 英文术语：驼峰、全大写缩写、或普通英文单词（3字母以上）
    terms += re.findall(r'[A-Z][a-zA-Z]{2,}|[A-Z]{2,}', text)
    return terms


# 跨域通用专有名词：中间件/云厂商/协议、以及知识实体 TYPE 前缀（非业务统一语言）。
# 实体前缀与 agent/modules/knowledge/ontology/model/contracts/glossary.md「实体缩写登记」hierarchy 列对齐；algorithm.md 只描述规则。
GENERIC_PROPER_NOUNS = frozenset({
    # 知识实体 TYPE 前缀（glossary hierarchy）
    'VC', 'BD', 'CAP', 'BL', 'BS', 'PL', 'SLN', 'MDG', 'TPL', 'BSD',
    'BC', 'AGG', 'AB', 'PD', 'PM', 'BP', 'BSP', 'FT', 'FR', 'UC', 'BR',
    'SYS', 'APP', 'MS', 'DS', 'ENT', 'TS', 'API', 'TBL', 'MW', 'CMP',
    # 消息 / 缓存 / 协调
    'Kafka', 'Redis', 'RabbitMQ', 'RocketMQ', 'Pulsar', 'ZooKeeper', 'Zookeeper',
    'Nacos', 'Consul', 'Etcd',
    # 数据库 / 搜索
    'MySQL', 'PostgreSQL', 'Postgres', 'MongoDB', 'Elasticsearch', 'ClickHouse',
    'Oracle', 'TiDB', 'HBase', 'Cassandra', 'Doris', 'StarRocks',
    # 运行时 / 框架 / 网关
    'Spring', 'SpringBoot', 'Dubbo', 'Netty', 'Tomcat', 'Nginx', 'JVM', 'Jvm',
    'Docker', 'Kubernetes', 'K8s', 'Istio', 'Helm', 'OpenAPI',
    # 协议 / 格式
    'HTTP', 'HTTPS', 'TCP', 'UDP', 'JSON', 'XML', 'YAML', 'REST', 'GRPC', 'gRPC',
    'SQL', 'GraphQL', 'WebSocket', 'Protobuf',
    # 云 / 可观测 / CI
    'AWS', 'Azure', 'GCP', 'Aliyun', '阿里云', '华为云', '腾讯云',
    'Prometheus', 'Grafana', 'Jenkins', 'GitLab', 'GitHub', 'SkyWalking',
    'KafkaConnect', 'Flink', 'Spark', 'Hadoop',
    # 文档模板 / 知识库导航噪音（正则切出的整词及其分词）
    '关系', '详细', '说明', '目录', '文件',
    '核实', '结论', '字段', '定义', '承接', '能力',
})


def is_business_preferred(term):
    """含汉字的候选视为业务术语优先；其余保留词次之。"""
    return bool(re.search(r'[\u4e00-\u9fff]', term))


def candidate_sort_key(item):
    """业务术语优先，同档按词频降序；stable 同频保留首次出现。"""
    term, count = item
    return (0 if is_business_preferred(term) else 1, -count)


def find_relevant_sections(seed_keywords, scan_dir, target_file):
    """只读扫描；排除目标及其所在的扫描根直属子树，读取失败则报错。"""
    matched_texts = []

    # 动态计算需排除的子目录名
    exclude_subdir = None
    abs_scan_dir = os.path.abspath(scan_dir)
    abs_target_dir = os.path.abspath(os.path.dirname(target_file))
    try:
        rel = os.path.relpath(abs_target_dir, abs_scan_dir)
        # rel 的第一个路径分量即为直接子目录名
        parts = rel.split(os.sep)
        if parts and parts[0] not in ('', '.', '..'):
            exclude_subdir = parts[0]
    except ValueError:
        # Windows 跨盘符时 relpath 可能抛出 ValueError，忽略排除逻辑
        pass

    def raise_walk_error(error):
        raise error

    target_path = os.path.realpath(target_file)
    for root, dirs, files in os.walk(abs_scan_dir, onerror=raise_walk_error):
        if root == abs_scan_dir and exclude_subdir:
            dirs[:] = [d for d in dirs if d != exclude_subdir]
        dirs.sort()
        for fname in sorted(files):
            if not fname.endswith('.md'):
                continue
            fpath = os.path.join(root, fname)
            if os.path.realpath(fpath) == target_path:
                continue
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    content = f.read()
            except (OSError, UnicodeError) as error:
                raise ValueError(f'无法读取扫描文档 {fpath}: {error}') from error

            sections = split_sections(content)

            for heading, body in sections:
                combined = heading + '\n' + body
                if any(kw in combined for kw in seed_keywords):
                    matched_texts.append(combined)

    return matched_texts


def collect_candidates(seed_keywords, scan_dir, target_file, top_n, extra_ignores=None):
    """
    上下文共现算法：
    1. 找到包含种子关键词的所有章节
    2. 提取这些章节中出现的所有词语
    3. 统计词频作为相关性分数
    4. 排除种子词、停用词、通用专有名词、ignores
    5. 业务术语（含汉字）优先，同档按词频降序，最多 top_n 个
    """
    matched_texts = find_relevant_sections(seed_keywords, scan_dir, target_file)

    if not matched_texts:
        return []

    # 统计所有匹配章节中的词频
    counter = Counter()
    for text in matched_texts:
        terms = extract_terms(text)
        counter.update(terms)

    # 过滤：排除种子词本身、单字、过于通用的词、跨域通用专有名词、用户 ignores
    stopwords = set(seed_keywords) | GENERIC_PROPER_NOUNS | set(extra_ignores or ()) | {
        # 中文虚词 / 连接词
        '的', '了', '在', '是', '和', '与', '或', '及', '等', '对', '为',
        '中', '上', '下', '内', '外', '前', '后', '该', '其', '此',
        '通过', '进行', '实现', '支持', '包含', '关联', '定义', '描述',
        '查询', '获取', '更新', '删除', '创建', '配置', '处理', '生成',
        # 过于宽泛的架构/业务词
        '管理', '系统', '服务', '数据', '业务', '应用', '技术', '架构',
        '设计', '方案', '策略', '规则', '模块', '功能', '接口', '流程',
        '信息', '内容', '说明', '概述', '概览', '文档', '章节', '小节',
        '业务架构', '应用架构', '技术架构', '数据架构', '产品架构',
        # Java / 编程通用词
        'String', 'List', 'Map', 'Set', 'Object', 'Class', 'Type',
        'ID', 'Id', 'Key', 'Value', 'Code', 'Name', 'Flag', 'Status',
        'Basic', 'Unit', 'Condition', 'Element', 'Base', 'Item',
        'Request', 'Response', 'Result', 'Error', 'Exception',
        'Service', 'Manager', 'Handler', 'Factory', 'Builder',
        'Controller', 'Repository', 'Entity', 'Model', 'DTO', 'VO',
        'NULL', 'TRUE', 'FALSE', 'GET', 'POST', 'PUT', 'DELETE',
        # 通用编程描述词（中文）
        '入参', '出参', '返回值', '参数', '字段', '属性', '方法', '函数',
        '唯一标识', '编码', '枚举', '聚合根', '值类型', '对象类型',
        '单位', '类型', '名称', '标识', '状态', '标志', '编号',
        # 噪音 / 占位符
        'README', 'TODO', 'TBD', 'XX', 'YY', 'ZZ', 'Xxx',
    }

    # most_common 保同频首次出现序；再按业务优先重排（stable）
    scored = [
        (term, count)
        for term, count in counter.most_common()
        if term not in stopwords and len(term) >= 2
    ]
    scored.sort(key=candidate_sort_key)

    return scored[:top_n]




# ─────────────────────────────────────────────
# Markdown 附录读写
# ─────────────────────────────────────────────

def decode_yaml_list_items(items_text):
    """解码附录 YAML 列表项（双引号 JSON / 单引号 / 裸词）。"""
    if not items_text:
        return []
    raw_items = re.findall(r'^[ \t]*-[ \t]+(.+)', items_text, re.MULTILINE)
    decoded = []
    for item in raw_items:
        item = item.strip()
        if item.startswith('"'):
            try:
                item = json.loads(item)
            except json.JSONDecodeError:
                pass  # 旧版 writer 原样写入词，例如 '"API"模式'。
        elif item.startswith("'"):
            quoted = re.fullmatch(r"'((?:[^']|'')*)'(?:[ \t]+#.*)?", item)
            if not quoted:
                raise ValueError('关键词单引号字符串未闭合或含不支持的尾部语法')
            item = quoted.group(1).replace("''", "'")
        if item:
            decoded.append(item)
    return decoded


def parse_csv_terms(raw):
    """逗号分隔词表：None=未传；否则返回去空白非空列表。"""
    if raw is None:
        return None
    return [s.strip() for s in raw.split(',') if s.strip()]


def read_appendix_lists(filepath):
    """读取附录 (keywords, ignores)；缺失任一则对应空列表。"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
    except FileNotFoundError:
        return [], []

    appendix = APPENDIX_RE.search(content)
    match = KEYWORD_BLOCK_RE.search(appendix.group() if appendix else '')
    if match:
        keywords = decode_yaml_list_items(match.group('keywords') or '')
        ignores = decode_yaml_list_items(match.group('ignores') or '')
        return keywords, ignores

    # 兼容旧格式：<!-- spec-tags ... -->
    match_old = re.search(
        r'<!--\s*spec-tags\s*\nkeywords:\s*\n((?:\s+-\s+.+\n?)*)\s*-->',
        content
    )
    if match_old:
        keywords = [k.strip() for k in re.findall(r'^\s+-\s+(.+)', match_old.group(1), re.MULTILINE)
                    if k.strip()]
        return keywords, []

    return [], []


def read_tags_from_file(filepath):
    """读取文件末尾 Markdown 附录中的 keywords 列表，不存在则返回空列表"""
    keywords, _ignores = read_appendix_lists(filepath)
    return keywords


def read_ignores_from_file(filepath):
    """读取附录 ignores 列表；无附录或不含 ignores 时返回空列表。"""
    _keywords, ignores = read_appendix_lists(filepath)
    return ignores


def format_appendix_block(keywords, ignores):
    """生成 ### 文档关键词 YAML 围栏；无 ignores 时省略该键以兼容旧读者。"""
    lines = ['### 文档关键词', '', '```yaml', 'keywords:']
    for k in keywords:
        lines.append('- ' + json.dumps(k, ensure_ascii=False))
    if ignores:
        lines.append('ignores:')
        for k in ignores:
            lines.append('- ' + json.dumps(k, ensure_ascii=False))
    lines.append('```')
    return '\n'.join(lines) + '\n'


def write_tags_to_file(filepath, keywords, ignores=None):
    """写入 keywords；ignores=None 时保留原附录 ignores，否则替换。"""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    if ignores is None:
        ignores = read_ignores_from_file(filepath)

    # 只替换关键词小节；其他附录正文保持原位。
    # JSON 字符串也是 YAML 字符串，避免 yes、数字、冒号等被解释为其他类型。
    new_block = format_appendix_block(keywords, ignores)
    content = LEGACY_TAGS_RE.sub('', content)
    appendix = APPENDIX_RE.search(content)
    if appendix:
        block = appendix.group()
        matches = list(KEYWORD_BLOCK_RE.finditer(block))
        if matches:
            # 首块原位替换，后续重复块移除。
            for match in reversed(matches):
                replacement = new_block if match == matches[0] else ''
                block = block[:match.start()] + replacement + block[match.end():]
        else:
            block = block.rstrip('\n') + '\n\n' + new_block + '\n'
        content = content[:appendix.start()] + block + content[appendix.end():]
    else:
        content = content.rstrip('\n') + '\n\n## 附录\n\n' + new_block

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)


# ─────────────────────────────────────────────
# 第一阶段主函数
# ─────────────────────────────────────────────



def phase1_scan(overview_file, scan_dir, seed_keywords, top_n, cli_ignores=None):
    """阶段1扫描：输出候选词 JSON 到 stdout，不做交互，不写文件"""
    extra_ignores = list(dict.fromkeys(list(cli_ignores or []) + read_ignores_from_file(overview_file)))
    scored_candidates = collect_candidates(
        seed_keywords, scan_dir, overview_file, top_n, extra_ignores=extra_ignores,
    )
    result = {
        "candidates": [
            {"term": term, "count": count}
            for term, count in scored_candidates
        ]
    }
    print(json.dumps(result, ensure_ascii=False))


def phase1_write(overview_file, seed_keywords, selected_str=None, ignored_str=None):
    """写入 keywords 和/或 ignores：可只更新一类；提供的一类为替换，未提供则保留。"""
    selected = parse_csv_terms(selected_str)
    ignored = parse_csv_terms(ignored_str)
    if selected is None and ignored is None:
        raise ValueError('须提供 --selected 和/或 --ignored')
    if (selected is not None and not selected) and (ignored is not None and not ignored):
        raise ValueError('--selected / --ignored 至少需要一个非空词')
    if selected is not None and not selected and ignored is None:
        raise ValueError('--selected 至少需要一个非空关键词')
    if ignored is not None and not ignored and selected is None:
        raise ValueError('--ignored 至少需要一个非空忽略词')

    if selected is not None:
        keywords = list(dict.fromkeys(seed_keywords + selected))
    else:
        keywords = read_tags_from_file(overview_file)

    if ignored is not None:
        ignores = list(dict.fromkeys(ignored))
    else:
        ignores = read_ignores_from_file(overview_file)

    overlap = sorted(set(keywords) & set(ignores))
    if overlap:
        raise ValueError('关键词与忽略词不能重叠：' + ', '.join(overlap))

    write_tags_to_file(overview_file, keywords, ignores)
    print(f'已写入 {len(keywords)} 个关键词、{len(ignores)} 个忽略词到 {overview_file}')
    print('关键词列表：' + (', '.join(keywords) if keywords else '（空）'))
    print('忽略词列表：' + (', '.join(ignores) if ignores else '（空）'))


# ─────────────────────────────────────────────
# 第二阶段：章节内容读取
# ─────────────────────────────────────────────

def get_section_content(filepath, anchor):
    """读取 filepath 中 anchor 对应章节的文本内容"""
    if not os.path.exists(filepath):
        return ''
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    if not anchor:
        return content

    lines = content.split('\n')
    section_lines = []
    in_section = False
    heading_level = 0
    pending_html_heading = False

    for line in lines:
        h_match = re.match(r'^(#{1,6})\s+(.*)', line)

        if in_section:
            if pending_html_heading and h_match:
                heading_level = len(h_match.group(1))
                pending_html_heading = False
                continue
            if h_match and len(h_match.group(1)) <= heading_level:
                break
            section_lines.append(line)
            if line.strip():
                pending_html_heading = False
        else:
            # HTML 锚点
            a_match = re.search(r'<a\s+id="([^"]+)"', line)
            if a_match and a_match.group(1) == anchor:
                in_section = True
                heading_level = 100
                pending_html_heading = True
                continue

            if h_match:
                h_text = h_match.group(2).lower()
                # GitHub Markdown 锚点规则：
                # 1. 全角括号（）、半角括号()、空格、/ 等标点直接删除（不转 -）
                # 2. 半角空格转 -
                # 3. 连续 - 保留（不合并），与 GitHub 实际行为一致
                h_text_github = re.sub(r'[（）\(\)、。，：:「」『』【】《》""''\'\"]', '', h_text)
                h_text_github = re.sub(r'[ /]', '-', h_text_github).strip('-')
                # 兼容旧逻辑（合并连续 -）
                h_text_merged = re.sub(r'-+', '-', h_text_github).strip('-')

                unquoted = urllib.parse.unquote(anchor)
                if anchor in (h_text_github, h_text_merged) or unquoted in (h_text_github, h_text_merged):
                    in_section = True
                    heading_level = len(h_match.group(1))

    return '\n'.join(section_lines)


def content_for_keyword_match(text):
    """phase 2 相关性判定用文本：去掉 HTML 注释，避免 <!-- … --> 误触发 ✅。"""
    if not text:
        return ''
    return re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)


def resolve_link(url, overview_dir):
    """将副标题列的相对 URL 解析为 (绝对文件路径, 锚点)"""
    if '#' in url:
        file_part, anchor = url.split('#', 1)
    else:
        file_part, anchor = url, ''

    abs_path = os.path.normpath(os.path.join(overview_dir, file_part))
    return abs_path, anchor


# ─────────────────────────────────────────────
# 第二阶段：表格行遍历与标记
# ─────────────────────────────────────────────

def is_table_data_row(line):
    """判断是否为表格数据行（非表头、非分隔行）"""
    stripped = line.strip()
    if not stripped.startswith('|'):
        return False
    if re.match(r'^\|\s*[-:]+\s*\|', stripped):
        return False  # 分隔行
    if '主标题' in stripped and '副标题' in stripped:
        return False  # 表头行
    return True


def extract_link_from_cell(cell):
    """从表格单元格中提取第一个 Markdown 链接的 URL"""
    match = re.search(r'\]\(([^)]+)\)', cell)
    return match.group(1) if match else None


def strip_check_mark(line):
    """只移除副标题列的 ✅，保留其他列的业务内容。"""
    parts = line.split('|')
    if len(parts) >= 4:
        parts[2] = re.sub(r'\s*✅', '', parts[2])
    return '|'.join(parts)


def add_check_mark(line):
    """在副标题列的链接文字后追加 ✅"""
    parts = line.split('|')
    if len(parts) >= 3:
        col2 = parts[2]
        col2_new = re.sub(r'(\]\([^)]+\))', r'\1 ✅', col2, count=1)
        parts[2] = col2_new
        return '|'.join(parts)
    return line


def phase2(overview_file):
    overview_dir = os.path.dirname(os.path.abspath(overview_file))

    keywords = read_tags_from_file(overview_file)
    if not keywords:
        print('错误：未找到关键词附录，请先执行 --phase 1-scan 和 --phase 1-write', file=sys.stderr)
        sys.exit(1)

    print(f'读取到 {len(keywords)} 个关键词')

    with open(overview_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    new_lines = []
    marked_count = 0
    skipped_count = 0
    tag_table = False

    for line in lines:
        cells = line.strip().split('|')
        if len(cells) >= 4 and cells[1].strip() == '主标题' and cells[2].strip() == '副标题':
            tag_table = True
            new_lines.append(line)
            continue
        if not line.strip().startswith('|'):
            tag_table = False
        if not tag_table or not is_table_data_row(line):
            new_lines.append(line)
            continue

        # 幂等：先去除已有 ✅
        clean_line = strip_check_mark(line)

        # 解析副标题列链接
        parts = clean_line.split('|')
        if len(parts) < 3:
            new_lines.append(clean_line)
            continue

        url = extract_link_from_cell(parts[2])
        if not url:
            new_lines.append(clean_line)
            continue

        filepath, anchor = resolve_link(url, overview_dir)
        section_content = get_section_content(filepath, anchor)
        matchable = content_for_keyword_match(section_content)

        # 判断相关性：任意关键词出现在章节正文（不含 HTML 注释）中（大小写不敏感）
        content_lower = matchable.lower()
        is_relevant = any(kw.lower() in content_lower for kw in keywords)

        if is_relevant:
            new_line = add_check_mark(clean_line)
            new_lines.append(new_line)
            marked_count += 1
        else:
            new_lines.append(clean_line)
            skipped_count += 1

    with open(overview_file, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)

    print(f'完成：标记 {marked_count} 行 ✅，跳过 {skipped_count} 行')


# ─────────────────────────────────────────────
# 第三阶段：架构摘录（五视角 ✅ → ## 架构摘录）
# ─────────────────────────────────────────────

def is_perspective_section_boundary(line):
    """节结束：下一 H2、--- 或 ## 附录"""
    stripped = line.strip()
    if re.match(r'^---\s*$', stripped):
        return True
    if re.match(r'^##\s+附录', stripped):
        return True
    if re.match(r'^##\s+', stripped):
        return True
    return False


def parse_perspective_sections(lines):
    """
    解析五视角 H2 节正文行。
    返回 (sections: {视角名: [行…]}, found: set[视角名])。
    """
    sections = {p: [] for p in PERSPECTIVE_ORDER}
    found = set()
    current = None

    for line in lines:
        stripped = line.rstrip('\n')
        m = PERSPECTIVE_H2_RE.match(stripped)
        if m:
            current = m.group(1)
            found.add(current)
            continue
        if current is not None:
            if is_perspective_section_boundary(line):
                current = None
                continue
            sections[current].append(line)

    for perspective in PERSPECTIVE_ORDER:
        if perspective not in found:
            print(f'警告：未找到视角 H2 [{perspective}]', file=sys.stderr)

    return sections, found


def row_has_check_in_subtitle(line):
    parts = line.split('|')
    return len(parts) >= 3 and '✅' in parts[2]


def excerpt_row_from_table_line(perspective, line):
    clean = strip_check_mark(line)
    parts = clean.split('|')
    if len(parts) < 3:
        return None
    col1 = parts[1].strip()
    col2 = parts[2].strip()
    return f'| {perspective} | {col1} | {col2} |'


def collect_excerpt_rows(lines):
    """按固定视角顺序收集摘录行；返回 (行字符串列表, 各视角计数)。"""
    sections, _found = parse_perspective_sections(lines)
    rows = []
    counts = {p: 0 for p in PERSPECTIVE_ORDER}

    for perspective in PERSPECTIVE_ORDER:
        tag_table = False
        for line in sections.get(perspective, []):
            cells = line.strip().split('|')
            if len(cells) >= 4 and cells[1].strip() == '主标题' and cells[2].strip() == '副标题':
                tag_table = True
                continue
            if not line.strip().startswith('|'):
                tag_table = False
            if not tag_table or not is_table_data_row(line):
                continue
            if not row_has_check_in_subtitle(line):
                continue
            row = excerpt_row_from_table_line(perspective, line)
            if row:
                rows.append(row)
                counts[perspective] += 1

    return rows, counts


def replace_excerpt_table(lines, excerpt_rows):
    """
    替换 ## 架构摘录 下表格数据区（保留节标题、表头、分隔行）。
    成功返回新 lines；缺少架构摘录节返回 None。
    """
    excerpt_start = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if re.match(r'^##\s+', stripped) and EXCERPT_HEADING in stripped:
            excerpt_start = i
            break

    if excerpt_start is None:
        return None

    excerpt_end = len(lines)
    for j in range(excerpt_start + 1, len(lines)):
        if re.match(r'^##\s+', lines[j].strip()):
            excerpt_end = j
            break

    sep_idx = None
    for j in range(excerpt_start, excerpt_end):
        if re.match(r'^\|\s*[-:]+\s*\|', lines[j].strip()):
            sep_idx = j
            break

    if sep_idx is None:
        return None

    data_start = sep_idx + 1
    new_lines = list(lines[:data_start])
    if excerpt_rows:
        for row in excerpt_rows:
            new_lines.append(row if row.endswith('\n') else row + '\n')
    else:
        new_lines.append(EXCERPT_EMPTY_ROW + '\n')
    data_end = data_start
    while data_end < excerpt_end and lines[data_end].strip().startswith('|'):
        data_end += 1
    new_lines.extend(lines[data_end:])
    return new_lines


def phase3(overview_file):
    with open(overview_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    excerpt_rows, counts = collect_excerpt_rows(lines)
    new_lines = replace_excerpt_table(lines, excerpt_rows)
    if new_lines is None:
        print(f'错误：未找到 ## {EXCERPT_HEADING} 或其表格分隔行', file=sys.stderr)
        sys.exit(1)

    with open(overview_file, 'w', encoding='utf-8') as f:
        f.writelines(new_lines)

    total = sum(counts.values())
    if total == 0:
        print('摘录 0 行（empty）')
        return

    parts = [f'{p} {counts[p]}' for p in PERSPECTIVE_ORDER if counts[p]]
    print(f'完成：摘录 {total} 行（{" / ".join(parts)}）')




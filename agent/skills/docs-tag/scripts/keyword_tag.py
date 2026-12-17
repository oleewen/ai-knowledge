#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
关键词附录 + 表行 ✅ + 架构摘录。Skill：仓库根执行；勿在非 TTY 用 --phase 1。
  python3 agent/skills/docs-tag/scripts/keyword_tag.py --file F --phase 1-scan --keywords … [--ignores …] [--scan-dir] [--top-n]
  python3 … --phase 1-write --keywords … [--selected A,B] [--ignored C,D]
  python3 … --phase 2
  python3 … --phase 3   # 或 excerpt：从五视角表 ✅ 行生成 ## 架构摘录
本地兼容：--phase 1 | 2 | 3 | all（1 含 input；all = 1→2→3）

1-scan 只读，不写目标文件。写入只发生在 1-write、2、3、excerpt、1、all 各自的分支。
"""

import argparse
import importlib.util
import os
import sys
import types
from pathlib import Path


def _load_keyword_domain():
    """向上查找 authoring 实现，不按固定父目录层数拼接。"""
    start = Path(__file__).resolve().parent
    relative = Path("modules/knowledge/authoring/src/maintenance/tag/keyword_tag.py")
    for directory in (start, *start.parents):
        candidate = directory / relative
        if not candidate.is_file():
            continue
        spec = importlib.util.spec_from_file_location("authoring_keyword_tag", candidate)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    raise ImportError("未找到 authoring keyword_tag")


_domain = _load_keyword_domain()
for _name, _value in vars(_domain).items():
    if _name.startswith("_") or isinstance(_value, types.ModuleType):
        continue
    globals()[_name] = _value
del _name, _value


def positive_int(value):
    """argparse：正整数"""
    try:
        ivalue = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f'{value} 不是有效整数')
    if ivalue < 1:
        raise argparse.ArgumentTypeError(f'{value} 必须大于 0')
    return ivalue


def parse_args():
    parser = argparse.ArgumentParser(description='概览关键词标记（spec-tags + ✅）')
    parser.add_argument('--file', required=True, help='目标 Markdown')
    parser.add_argument('--phase',
                        choices=['1', '2', '3', 'excerpt', 'all', '1-scan', '1-write'],
                        required=True,
                        help='1=交互候选; 2=打勾; 3/excerpt=架构摘录; all=1→2→3; 1-scan/1-write=Skill')
    parser.add_argument('--keywords', nargs='+', default=[],
                        help='种子词（phase 含 1/1-scan/1-write/all 时必填）')
    parser.add_argument('--ignores', nargs='+', default=[],
                        help='扫描阶段额外忽略词；与附录 ignores 合并过滤候选')
    parser.add_argument('--scan-dir', default=None,
                        help='共现扫描目录；默认取 overview/ 的父级 knowledge/；无法推断时须显式指定')
    parser.add_argument('--top-n', type=positive_int, default=30,
                        help='Top-N 候选（正整数）')
    parser.add_argument('--selected', default=None,
                        help='1-write：逗号分隔选中关键词；可与 --ignored 二选一或同用')
    parser.add_argument('--ignored', default=None,
                        help='1-write：逗号分隔忽略词；可与 --selected 二选一或同用')
    return parser.parse_args()


def interactive_select(scored_candidates, top_n):
    """终端展示候选词列表（含共现频率），用户多选后返回选中词列表"""
    if not scored_candidates:
        print('未找到相关候选词。')
        return []

    max_count = scored_candidates[0][1] if scored_candidates else 1

    print(f'\n=== 候选关键词列表（按共现频率排序，Top {top_n}）===')
    for i, (c, count) in enumerate(scored_candidates, 1):
        # 归一化为 1-6 格的方块条
        bar_len = max(1, round(count / max_count * 6))
        bar = '█' * bar_len
        print(f'  {i:3d}. [{bar:<6}] ({count:3d}次)  {c}')
    print('\n输入编号选择（逗号分隔，如 1,3,5），输入 all 全选，输入 q 退出：')

    candidates = [c for c, _ in scored_candidates]

    while True:
        try:
            raw = input('> ').strip()
        except (EOFError, KeyboardInterrupt):
            return []

        if raw.lower() == 'q':
            return []
        if raw.lower() == 'all':
            return list(candidates)
        try:
            indices = [int(x.strip()) for x in raw.split(',') if x.strip()]
            selected = []
            valid = True
            for idx in indices:
                if 1 <= idx <= len(candidates):
                    selected.append(candidates[idx - 1])
                else:
                    print(f'编号 {idx} 超出范围（1–{len(candidates)}），请重新输入。')
                    valid = False
                    break
            if valid:
                return selected
        except ValueError:
            print('输入格式错误，请输入数字编号（逗号分隔）或 all。')


def phase1(overview_file, seed_keywords, scan_dir, top_n, cli_ignores=None):
    print(f'种子关键词：{seed_keywords}')
    print(f'正在扫描 {scan_dir} ...')

    extra_ignores = list(dict.fromkeys(list(cli_ignores or []) + read_ignores_from_file(overview_file)))
    scored_candidates = collect_candidates(
        seed_keywords, scan_dir, overview_file, top_n, extra_ignores=extra_ignores,
    )

    if not scored_candidates:
        print('未找到相关候选词，请尝试其他关键词。')
        return False

    selected = interactive_select(scored_candidates, top_n)

    if not selected:
        print('未选择任何关键词，退出。')
        return False

    # 构建选中词的分数映射（共现频率，用于排序写入）
    score_map = {c: count for c, count in scored_candidates}
    # 种子词赋予最高优先级
    for seed in seed_keywords:
        score_map[seed] = 999999

    # 仅保留本次种子词 + 选中词，不合并旧词（替换模式）；保留原 ignores
    all_keywords = list(dict.fromkeys(seed_keywords + selected))

    # 按相关性分数降序排序写入
    merged = sorted(all_keywords, key=lambda k: -score_map.get(k, 0))

    write_tags_to_file(overview_file, merged)
    print(f'\n已写入 {len(merged)} 个关键词到 {overview_file}（按相关性排序）')
    print('关键词列表：' + ', '.join(merged))
    return True


def main():
    args = parse_args()

    if not os.path.isfile(args.file):
        print(f'错误：文件不存在：{args.file}', file=sys.stderr)
        sys.exit(1)

    if args.phase in ('1-scan', '1', 'all'):
        args.scan_dir = resolve_scan_dir(args.scan_dir, args.file)
        if not os.path.isdir(args.scan_dir):
            raise ValueError(f'扫描目录不存在：{args.scan_dir}')

    if args.phase == '1-scan':
        if not args.keywords:
            print('错误：--phase 1-scan 时必须提供 --keywords', file=sys.stderr)
            sys.exit(1)
        phase1_scan(
            args.file, args.scan_dir, args.keywords, args.top_n,
            cli_ignores=args.ignores,
        )

    elif args.phase == '1-write':
        if not args.keywords:
            print('错误：--phase 1-write 时必须提供 --keywords', file=sys.stderr)
            sys.exit(1)
        if args.selected is None and args.ignored is None:
            print('错误：--phase 1-write 时须提供 --selected 和/或 --ignored', file=sys.stderr)
            sys.exit(1)
        phase1_write(args.file, args.keywords, args.selected, args.ignored)

    elif args.phase in ('1', 'all'):
        if not args.keywords:
            print('错误：--phase 1 或 --phase all 时必须提供 --keywords', file=sys.stderr)
            sys.exit(1)
        written = phase1(
            args.file, args.keywords, args.scan_dir, args.top_n,
            cli_ignores=args.ignores,
        )
        if args.phase == 'all' and written:
            phase2(args.file)
            phase3(args.file)

    elif args.phase == '2':
        phase2(args.file)

    elif args.phase in ('3', 'excerpt'):
        phase3(args.file)


if __name__ == '__main__':
    try:
        main()
    except (OSError, UnicodeError, ValueError) as error:
        print(f'错误：{error}', file=sys.stderr)
        sys.exit(1)

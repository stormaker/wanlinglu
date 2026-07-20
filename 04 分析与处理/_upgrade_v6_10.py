#!/usr/bin/env python3
"""
词典升级 v6.9 → v6.10 — L15《宛陵录》全量回流（对比强化学习）

方法：
  1. `_align_dump.py 15 8 4` 把 L15 原始 ASR 与人工精校稿做句级整列；
  2. 时间戳作为硬断点，差分块两侧各取最多 4 个等价字符作上下文锚点；
  3. `from` / `to` 均由原稿真实子串恢复，禁止手工转录；
  4. 跳过纯单字助词增删和会改变旧讲的通用口语规则；
  5. 升级后必须运行 `_residual.py`，验证 L1-L14 零退化。

用法：
    python3 _align_dump.py 15 8 4
    python3 _upgrade_v6_10.py
    python3 _residual.py
"""

import json
import os
from pathlib import Path


ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
L15_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_15_语音稿.txt'
if not L15_ASR.exists():
    L15_ASR = L15_ASR.with_suffix('.md')
TSV = ROOT / '04 分析与处理' / 'L15_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.9'
TARGET_VERSION = '6.10'
TARGET_DATE = '2026-07-20'

# v6.9 的两条裸词规则会稳定误伤：
# - “怀疑 → 幻翊”会改坏 L15 正常语境“不再怀疑”；
# - “32 → 三十二”会改坏说话人时间戳，删除后 L1-L15 全部改善。
RULES_TO_DELETE = {'怀疑', '32'}

# 该差分是讲者收尾口语的顺稿，不是 ASR 误听；且会命中 L13。
RULES_TO_SKIP = {'我们今天就学习到这'}


def classify(source, target, source_length):
    text = source + target
    if any(word in text for word in ('善知识', '同修', '吉祥如意')):
        return '欢迎'
    if any(word in text for word in (
        '黄檗', '宛陵', '达摩', '六祖', '临济', '释迦牟尼',
        '大般涅槃经', '心王铭', '丈六金身', '随处作主',
    )):
        return '公案专名'
    if source_length >= 6:
        return '经文整句'
    if any(word in text for word in (
        '妄', '见', '相', '觉', '心', '性', '菩提', '佛', '无生',
        '迷悟', '忘机', '魔境', '自心', '自性', '知见', '无依倚',
    )):
        return '心性见知'
    return '其他'


def priority_of(source_length):
    if source_length >= 18:
        return 100
    if source_length >= 6:
        return 90
    if source_length >= 2:
        return 85
    return 80


def load_candidates():
    rows = TSV.read_text(encoding='utf-8').splitlines()
    if not rows or not rows[0].startswith('len_a\tlen_g\t'):
        raise ValueError(f'差分文件表头异常：{TSV}')

    candidates = []
    skipped_filler = 0
    skipped_policy = 0
    for line_number, line in enumerate(rows[1:], start=2):
        parts = line.split('\t')
        if len(parts) < 5:
            raise ValueError(f'差分文件第 {line_number} 行字段不足')
        source_length, target_length = int(parts[0]), int(parts[1])
        source, target = parts[3], parts[4]
        if ((source_length <= 1 and target_length == 0)
                or (source_length == 0 and target_length <= 1)):
            skipped_filler += 1
            continue
        if source in RULES_TO_SKIP:
            skipped_policy += 1
            continue
        if not source or source == target:
            continue
        candidates.append({
            'from': source,
            'to': target,
            'priority': priority_of(source_length),
            'category': classify(source, target, source_length),
        })
    return candidates, skipped_filler, skipped_policy


def write_json_atomically(path, data):
    temp_path = path.with_name(path.name + '.tmp')
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    os.replace(temp_path, path)


def main():
    if not L15_ASR.exists():
        raise FileNotFoundError(f'找不到 L15 语音稿：{L15_ASR}')
    if not TSV.exists():
        raise FileNotFoundError(f'找不到 L15 整列差分：{TSV}')

    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    base_version = dictionary.get('meta', {}).get('version')
    if base_version != EXPECTED_BASE_VERSION:
        raise ValueError(
            f'升级基线必须是 v{EXPECTED_BASE_VERSION}，当前是 v{base_version}'
        )
    if dictionary['meta'].get('total_entries') != len(dictionary.get('rules', [])):
        raise ValueError('词典 meta.total_entries 与 rules 实际条数不一致')

    asr = L15_ASR.read_text(encoding='utf-8')
    candidates, skipped_filler, skipped_policy = load_candidates()
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        examples = '\n'.join(f"  - {rule['from']}" for rule in unresolved[:10])
        raise ValueError(f'{len(unresolved)} 条候选规则无法 literal 命中 L15 ASR：\n{examples}')

    backup_path = DICT_PATH.with_suffix('.v6.9.bak.json')
    if not backup_path.exists():
        backup_path.write_text(
            json.dumps(dictionary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
        )

    before = len(dictionary['rules'])
    dictionary['rules'] = [
        rule for rule in dictionary['rules'] if rule['from'] not in RULES_TO_DELETE
    ]
    deleted = before - len(dictionary['rules'])
    if deleted != len(RULES_TO_DELETE):
        raise ValueError(
            f'计划删除 {len(RULES_TO_DELETE)} 条规则，实际删除 {deleted} 条'
        )

    existing = {rule['from'] for rule in dictionary['rules']}
    added = 0
    for rule in candidates:
        if rule['from'] in existing:
            continue
        dictionary['rules'].append(rule)
        existing.add(rule['from'])
        added += 1

    dictionary['meta']['version'] = TARGET_VERSION
    dictionary['meta']['date'] = TARGET_DATE
    dictionary['meta']['total_entries'] = len(dictionary['rules'])
    dictionary['meta']['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L15《宛陵录》全量回流（对比强化学习）—删除 {deleted} 条，'
            f'新增 {added} 条。覆盖底本【上堂·其一】末段：任汝会得少许道理/'
            '达摩面壁/忘机是佛道分别是魔境/天真自性本无迷悟/'
            '了了见无一物亦无人亦无佛/绝纤毫的量是无依倚无粘缀/'
            '一道清流是自性无生法忍/真佛无口不解说法真听无耳其谁闻乎。'
            '方法：句级整列 + 时间戳硬断点 + 两侧 4 字等价上下文锚点；'
            'from/to 均取原稿真实子串，literal 命中 100%；'
            '过滤纯单字助词增删和跨讲误伤口语规则。'
        ),
    })

    write_json_atomically(DICT_PATH, dictionary)
    print(f'候选规则：{len(candidates)} 条，literal 命中 {len(candidates)} 条')
    print(f'跳过纯助词增删：{skipped_filler} 块；策略过滤：{skipped_policy} 块')
    print(f'删除：{deleted} 条；新增：{added} 条')
    print(f'✓ 词典已升级到 v{TARGET_VERSION}（{len(dictionary["rules"])} 条）')
    print(f'✓ v6.9 备份：{backup_path}')


if __name__ == '__main__':
    main()

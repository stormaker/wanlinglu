#!/usr/bin/env python3
"""
词典升级 v6.10 → v6.11 — L16《宛陵录》全量回流（对比强化学习）

方法：
  1. `_align_dump.py 16 8 4` 把 L16 原始 ASR 与人工精校稿做句级整列；
  2. 时间戳作为硬断点，差分块两侧各取最多 4 个等价字符作上下文锚点；
  3. `from` / `to` 均由原稿真实子串恢复，禁止手工转录；
  4. 跳过所有纯增删块，防止把人工顺稿/删减误学为 ASR 替换规则；
  5. 删除 L17 首跑暴露的历史裸词误伤，改为上下文锚定规则；
  6. 清理历史重复 `from`，保留最高优先级规则，消除顺序依赖；
  7. 升级后必须运行 `_residual.py`，验证 L1-L15 零退化。

用法：
    python3 _align_dump.py 16 8 4
    python3 _upgrade_v6_11.py
    python3 _residual.py
"""

import json
import os
from pathlib import Path


ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
L16_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_16_语音稿.txt'
if not L16_ASR.exists():
    L16_ASR = L16_ASR.with_suffix('.md')
TSV = ROOT / '04 分析与处理' / 'L16_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.10'
TARGET_VERSION = '6.11'
TARGET_DATE = '2026-07-24'

# L16 人工稿比 ASR 短，差分中包含讲者口语删减。纯增删不是 ASR 误听，
# 不应作为词典规则；替换块仍须 literal 命中并经过 L1-L16 全量回归。
RULES_TO_SKIP = set()

# L17 首跑证明以下历史裸词会稳定误伤正常词组：
#   非常之事 / 我慢之心 / 一时间就 / 铸造而成 / 事情的发展 / 福建人
# 删除后，用下方上下文规则保留旧讲真正需要的修订。
RULES_TO_DELETE = {'之事', '之心', '间就', '铸造', '的发', '福建'}

SAFE_CONTEXT_RULES = [
    {
        'from': '倾尽善之事了',
        'to': '亲近善知识了',
        'priority': 90,
        'category': '上下文安全修复',
    },
    {
        'from': '能够与之心相应了',
        'to': '能够与自心相应了',
        'priority': 90,
        'category': '上下文安全修复',
    },
    {
        'from': '守鬼之心',
        'to': '收归自心',
        'priority': 90,
        'category': '上下文安全修复',
    },
    {
        'from': '去铸造、去跑',
        'to': '去住着、去跑',
        'priority': 90,
        'category': '上下文安全修复',
    },
    {
        'from': '不铸造任何',
        'to': '不住着任何',
        'priority': 90,
        'category': '上下文安全修复',
    },
    {
        'from': '真正的发的只有',
        'to': '真正得法的只有',
        'priority': 90,
        'category': '上下文安全修复',
    },
    {
        'from': '起一个福建',
        'to': '起一个“佛见”',
        'priority': 90,
        'category': '上下文安全修复',
    },
    {
        'from': '有一个福建',
        'to': '有一个“佛见”',
        'priority': 90,
        'category': '上下文安全修复',
    },
    {
        'from': '起心于福建时',
        'to': '起心于“佛见”时',
        'priority': 90,
        'category': '上下文安全修复',
    },
]


def classify(source, target, source_length):
    text = source + target
    if any(word in text for word in ('善知识', '同修', '吉祥如意')):
        return '欢迎'
    if any(word in text for word in (
        '黄檗', '宛陵', '达摩', '六祖', '释迦牟尼', '弥勒',
        '圆觉经', '阿鼻地狱', '大迦叶', '续佛慧命', '如来家业',
    )):
        return '公案专名'
    if source_length >= 6:
        return '经文整句'
    if any(word in text for word in (
        '妄', '见', '相', '觉', '心', '性', '菩提', '佛', '无生',
        '自心', '自性', '知见', '无修', '无证', '末法', '见性',
        '临命终', '生死', '习气', '善护念', '心意识', '关棙子',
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
    skipped_insert_delete = 0
    skipped_policy = 0
    for line_number, line in enumerate(rows[1:], start=2):
        parts = line.split('\t')
        if len(parts) < 5:
            raise ValueError(f'差分文件第 {line_number} 行字段不足')
        source_length, target_length = int(parts[0]), int(parts[1])
        source, target = parts[3], parts[4]
        if source_length == 0 or target_length == 0:
            skipped_insert_delete += 1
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
    return candidates, skipped_insert_delete, skipped_policy


def deduplicate_rules(rules):
    """同一 from 只保留最高优先级规则；同优先级目标冲突时拒绝升级。"""
    selected = {}
    removed = 0
    for index, rule in enumerate(rules):
        source = rule['from']
        previous = selected.get(source)
        if previous is None:
            selected[source] = (index, rule)
            continue
        previous_index, previous_rule = previous
        if rule['priority'] == previous_rule['priority'] and rule['to'] != previous_rule['to']:
            raise ValueError(
                f'重复 from 存在同优先级冲突：{source!r} -> '
                f'{previous_rule["to"]!r} / {rule["to"]!r}'
            )
        if rule['priority'] > previous_rule['priority']:
            selected[source] = (index, rule)
        removed += 1
    kept_indexes = {index for index, _ in selected.values()}
    return [rule for index, rule in enumerate(rules) if index in kept_indexes], removed


def write_json_atomically(path, data):
    temp_path = path.with_name(path.name + '.tmp')
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    os.replace(temp_path, path)


def main():
    if not L16_ASR.exists():
        raise FileNotFoundError(f'找不到 L16 语音稿：{L16_ASR}')
    if not TSV.exists():
        raise FileNotFoundError(f'找不到 L16 整列差分：{TSV}')

    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    base_version = dictionary.get('meta', {}).get('version')
    if base_version != EXPECTED_BASE_VERSION:
        raise ValueError(
            f'升级基线必须是 v{EXPECTED_BASE_VERSION}，当前是 v{base_version}'
        )
    if dictionary['meta'].get('total_entries') != len(dictionary.get('rules', [])):
        raise ValueError('词典 meta.total_entries 与 rules 实际条数不一致')

    asr = L16_ASR.read_text(encoding='utf-8')
    candidates, skipped_insert_delete, skipped_policy = load_candidates()
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        examples = '\n'.join(f"  - {rule['from']}" for rule in unresolved[:10])
        raise ValueError(f'{len(unresolved)} 条候选规则无法 literal 命中 L16 ASR：\n{examples}')

    backup_path = DICT_PATH.with_suffix('.v6.10.bak.json')
    if not backup_path.exists():
        backup_path.write_text(
            json.dumps(dictionary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
        )

    before_delete = len(dictionary['rules'])
    dictionary['rules'] = [
        rule for rule in dictionary['rules'] if rule['from'] not in RULES_TO_DELETE
    ]
    deleted = before_delete - len(dictionary['rules'])
    if deleted != len(RULES_TO_DELETE):
        raise ValueError(
            f'计划删除 {len(RULES_TO_DELETE)} 条误伤规则，实际删除 {deleted} 条'
        )

    dictionary['rules'], deduplicated = deduplicate_rules(dictionary['rules'])

    existing = {rule['from'] for rule in dictionary['rules']}
    added = 0
    for rule in candidates:
        if rule['from'] in existing:
            continue
        dictionary['rules'].append(rule)
        existing.add(rule['from'])
        added += 1

    safe_added = 0
    for rule in SAFE_CONTEXT_RULES:
        if rule['from'] in existing:
            continue
        dictionary['rules'].append(rule)
        existing.add(rule['from'])
        safe_added += 1

    dictionary['meta']['version'] = TARGET_VERSION
    dictionary['meta']['date'] = TARGET_DATE
    dictionary['meta']['total_entries'] = len(dictionary['rules'])
    dictionary['meta']['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L16《宛陵录》全量回流（对比强化学习）—删除 L17 首跑暴露的'
            f'裸词误伤 {deleted} 条，补入上下文安全规则 {safe_added} 条，'
            f'清理重复规则 {deduplicated} 条，新增 L16 锚定规则 {added} 条。'
            '覆盖底本【上堂·其一】后续：预前若打不彻/'
            '腊月三十夜/临命终抵敌生死/天生弥勒自然释迦/'
            '闲神野鬼与病苦/闲时办得下忙时得用/临渴掘井/'
            '口头三昧/续佛慧命/行脚参学/趁色力康健/关棙子。'
            '方法：句级整列 + 时间戳硬断点 + 两侧 4 字等价上下文锚点；'
            'from/to 均取原稿真实子串，literal 命中 100%；'
            '过滤全部纯增删块，并拒绝重复 from，消除顺序依赖；'
            'L17 首跑误伤改为上下文规则。'
        ),
    })

    write_json_atomically(DICT_PATH, dictionary)
    print(f'候选规则：{len(candidates)} 条，literal 命中 {len(candidates)} 条')
    print(f'跳过纯增删：{skipped_insert_delete} 块；策略过滤：{skipped_policy} 块')
    print(
        f'删除裸词误伤：{deleted} 条；补入上下文规则：{safe_added} 条；'
        f'清理重复规则：{deduplicated} 条；新增 L16 规则：{added} 条'
    )
    print(f'✓ 词典已升级到 v{TARGET_VERSION}（{len(dictionary["rules"])} 条）')
    print(f'✓ v6.10 备份：{backup_path}')


if __name__ == '__main__':
    main()

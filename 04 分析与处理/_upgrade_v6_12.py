#!/usr/bin/env python3
"""
将 L17 人工精校结果回流到 ASR 词典，v6.11 -> v6.12。

安全约束：
1. 只接受 `_align_dump.py 17 8 4` 产生的真实 ASR 子串；
2. 过滤纯插入/删除块，避免把口语顺稿当成误听规则；
3. 拒绝重复 from、目标冲突和无法 literal 命中的候选；
4. 原子写入词典，并保留 v6.11 备份。
"""

import json
import os
from pathlib import Path


ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
L17_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_17_语音稿.txt'
if not L17_ASR.exists():
    L17_ASR = L17_ASR.with_suffix('.md')
TSV = ROOT / '04 分析与处理' / 'L17_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.11'
TARGET_VERSION = '6.12'
TARGET_DATE = '2026-08-01'

# L17 人工精校证明这条裸词规则会把正常连词「即使」误改为「只是」。
# 对 L1-L16 逐讲试算后，删除它使所有相关讲次的相似度上升或不变。
RULES_TO_DELETE = {'即使', '这是啊', '借此', '中心'}

# L18 首跑发现的明确误伤。历史裸词仍有旧讲收益，因此用低优先级
# 长上下文把已误改的 L18 片段恢复，不改变 L1-L17 的旧命中。
L18_SAFE_RECOVERY_RULES = [
    {
        'from': '他就完全不庄严，想干什么就干什么',
        'to': '他就完全不张扬，想干什么就干什么',
        'priority': 50,
        'category': 'L18上下文误伤恢复',
    },
    {
        'from': '在佛殿里这个佛相前面在磕头',
        'to': '在佛殿里这个佛像前面在磕头',
        'priority': 50,
        'category': 'L18上下文误伤恢复',
    },
    {
        'from': '刚才主是他还在佛相前磕头礼佛',
        'to': '刚才主是他还在佛像前磕头礼佛',
        'priority': 50,
        'category': 'L18上下文误伤恢复',
    },
    {
        'from': '当你以为他会跟你认筏的时候',
        'to': '当你以为他会跟你认罚的时候',
        'priority': 50,
        'category': 'L18上下文误伤恢复',
    },
    {
        'from': '这已经隔了一乘，已经',
        'to': '这已经隔了一层，已经',
        'priority': 50,
        'category': 'L18上下文误伤恢复',
    },
]


def priority_of(source_length):
    if source_length >= 18:
        return 100
    if source_length >= 6:
        return 90
    if source_length >= 2:
        return 85
    return 80


def classify(source, target, source_length):
    text = source + target
    if any(word in text for word in ('黄檗', '达摩', '赵州', '临济', '高峰妙')):
        return '公案专名'
    if any(word in text for word in ('佛性', '自性', '无字', '参话头', '见性', '心念')):
        return '心性见知'
    if source_length >= 6:
        return '经文整句'
    return '其他'


def load_candidates():
    lines = TSV.read_text(encoding='utf-8').splitlines()
    if not lines or not lines[0].startswith('len_a\tlen_g\t'):
        raise ValueError(f'差分文件表头异常：{TSV}')

    candidates = []
    skipped_insert_delete = 0
    seen = {}
    for line_number, line in enumerate(lines[1:], start=2):
        parts = line.split('\t')
        if len(parts) < 5:
            raise ValueError(f'差分文件第 {line_number} 行字段不足')
        source_length, target_length = int(parts[0]), int(parts[1])
        source, target = parts[3], parts[4]
        if source_length == 0 or target_length == 0:
            skipped_insert_delete += 1
            continue
        if not source or source == target:
            continue
        previous = seen.get(source)
        if previous is not None:
            raise ValueError(f'候选 from 重复：{source!r}（第 {previous}/{line_number} 行）')
        seen[source] = line_number
        candidates.append({
            'from': source,
            'to': target,
            'priority': priority_of(source_length),
            'category': classify(source, target, source_length),
        })
    return candidates, skipped_insert_delete


def write_json_atomically(path, data):
    temp_path = path.with_name(path.name + '.tmp')
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    os.replace(temp_path, path)


def main():
    if not L17_ASR.exists():
        raise FileNotFoundError(f'找不到 L17 语音稿：{L17_ASR}')
    if not TSV.exists():
        raise FileNotFoundError(f'找不到 L17 整列差分：{TSV}')

    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    base_version = dictionary.get('meta', {}).get('version')
    if base_version != EXPECTED_BASE_VERSION:
        raise ValueError(f'升级基线必须是 v{EXPECTED_BASE_VERSION}，当前是 v{base_version}')
    if dictionary['meta'].get('total_entries') != len(dictionary.get('rules', [])):
        raise ValueError('词典 meta.total_entries 与 rules 实际条数不一致')

    asr = L17_ASR.read_text(encoding='utf-8')
    candidates, skipped_insert_delete = load_candidates()
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        examples = '\n'.join(f"  - {rule['from']}" for rule in unresolved[:10])
        raise ValueError(f'{len(unresolved)} 条候选无法 literal 命中 L17 ASR：\n{examples}')

    existing = {rule['from']: rule for rule in dictionary['rules']}
    conflicts = [
        rule for rule in candidates
        if rule['from'] in existing and existing[rule['from']]['to'] != rule['to']
    ]
    if conflicts:
        examples = '\n'.join(
            f"  - {rule['from']!r}: {existing[rule['from']]['to']!r} / {rule['to']!r}"
            for rule in conflicts[:10]
        )
        raise ValueError(f'{len(conflicts)} 条候选与现有词典目标冲突：\n{examples}')

    new_rules = [rule for rule in candidates if rule['from'] not in existing]
    backup_path = DICT_PATH.with_suffix('.v6.11.bak.json')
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
        raise ValueError(f'计划删除 {len(RULES_TO_DELETE)} 条误伤规则，实际删除 {deleted} 条')

    dictionary['rules'].extend(new_rules)
    existing_after_upgrade = {rule['from'] for rule in dictionary['rules']}
    recovery_rules = [
        rule for rule in L18_SAFE_RECOVERY_RULES
        if rule['from'] not in existing_after_upgrade
    ]
    dictionary['rules'].extend(recovery_rules)
    dictionary['meta']['version'] = TARGET_VERSION
    dictionary['meta']['date'] = TARGET_DATE
    dictionary['meta']['total_entries'] = len(dictionary['rules'])
    dictionary['meta']['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L17《宛陵录》人工精校回流：删除裸词误伤 {deleted} 条，'
            f'新增 {len(new_rules)} 条'
            f'双侧上下文锚定规则，补入 L18 首跑误伤恢复 '
            f'{len(recovery_rules)} 条，过滤纯增删 {skipped_insert_delete} 块。'
        ),
    })
    write_json_atomically(DICT_PATH, dictionary)

    print(f'基线：v{EXPECTED_BASE_VERSION} / {len(dictionary["rules"]) - len(new_rules) - len(recovery_rules) + deleted} 条')
    print(f'差分候选：{len(candidates)} 条（过滤纯增删 {skipped_insert_delete} 块）')
    print(f'删除裸词误伤：{deleted} 条')
    print(f'新增：{len(new_rules)} 条')
    print(f'L18 上下文误伤恢复：{len(recovery_rules)} 条')
    print(f'完成：v{TARGET_VERSION} / {len(dictionary["rules"])} 条')
    print(f'备份：{backup_path}')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""L19 人工精校回流：v6.13 -> v6.14。"""

import json
import os
from pathlib import Path


ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
ASR_PATH = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_19_语音稿.md'
TSV_PATH = ROOT / '04 分析与处理' / 'L19_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.13'
TARGET_VERSION = '6.14'
TARGET_DATE = '2026-08-12'

# 回归阶段若发现某条 L19 候选误伤旧讲，在此按真实 from 精确排除。
RULES_TO_SKIP = set()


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
    if any(word in text for word in (
        '南泉', '黄檗', '沩山', '仰山', '马祖', '威音王', '王老师孙',
    )):
        return '公案专名'
    if any(word in text for word in (
        '自性', '佛性', '定慧', '禅门', '法性', '三千大千世界', '芥子',
    )):
        return '心性见知'
    if source_length >= 6:
        return '经文整句'
    return '其他'


def load_candidates():
    lines = TSV_PATH.read_text(encoding='utf-8').splitlines()
    if not lines or not lines[0].startswith('len_a\tlen_g\t'):
        raise ValueError(f'差分文件表头异常：{TSV_PATH}')

    candidates = []
    skipped_insert_delete = 0
    skipped_by_regression = 0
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
        if not source or not target or source == target:
            continue
        if source in RULES_TO_SKIP:
            skipped_by_regression += 1
            continue
        if source in seen:
            raise ValueError(
                f'候选 from 重复：{source!r}（第 {seen[source]}/{line_number} 行）'
            )
        seen[source] = line_number
        candidates.append({
            'from': source,
            'to': target,
            'priority': priority_of(source_length),
            'category': classify(source, target, source_length),
            'context_anchored': True,
        })
    return candidates, skipped_insert_delete, skipped_by_regression


def write_json_atomically(path, data):
    temp_path = path.with_name(path.name + '.tmp')
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    os.replace(temp_path, path)


def main():
    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    version = dictionary.get('meta', {}).get('version')
    if version != EXPECTED_BASE_VERSION:
        raise ValueError(
            f'升级基线必须是 v{EXPECTED_BASE_VERSION}，当前是 v{version}'
        )
    if dictionary['meta'].get('total_entries') != len(dictionary.get('rules', [])):
        raise ValueError('词典 meta.total_entries 与 rules 实际条数不一致')

    asr = ASR_PATH.read_text(encoding='utf-8')
    candidates, skipped_insert_delete, skipped_by_regression = load_candidates()
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        raise ValueError(f'{len(unresolved)} 条候选无法 literal 命中 L19 ASR')

    existing = {rule['from']: rule for rule in dictionary['rules']}
    if len(existing) != len(dictionary['rules']):
        raise ValueError('现有词典含重复 from')
    conflicts = [
        rule for rule in candidates
        if rule['from'] in existing and existing[rule['from']]['to'] != rule['to']
    ]
    if conflicts:
        raise ValueError(f'{len(conflicts)} 条候选与现有词典目标冲突')

    new_rules = [rule for rule in candidates if rule['from'] not in existing]
    backup_path = DICT_PATH.with_suffix('.v6.13.bak.json')
    if not backup_path.exists():
        backup_path.write_text(
            json.dumps(dictionary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
        )

    dictionary['rules'].extend(new_rules)
    dictionary['meta']['version'] = TARGET_VERSION
    dictionary['meta']['date'] = TARGET_DATE
    dictionary['meta']['total_entries'] = len(dictionary['rules'])
    dictionary['meta']['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L19《宛陵录》人工精校回流：新增 {len(new_rules)} 条'
            f'双侧上下文锚定规则，过滤纯增删 {skipped_insert_delete} 块，'
            f'回归排除 {skipped_by_regression} 条。'
        ),
    })
    write_json_atomically(DICT_PATH, dictionary)

    print(f'基线：v{EXPECTED_BASE_VERSION} / {len(dictionary["rules"]) - len(new_rules)} 条')
    print(f'差分候选：{len(candidates)} 条（过滤纯增删 {skipped_insert_delete} 块）')
    print(f'回归排除：{skipped_by_regression} 条')
    print(f'新增：{len(new_rules)} 条')
    print(f'完成：v{TARGET_VERSION} / {len(dictionary["rules"])} 条')
    print(f'备份：{backup_path}')


if __name__ == '__main__':
    main()

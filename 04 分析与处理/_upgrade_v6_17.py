#!/usr/bin/env python3
"""L21 人工精校稿回流：v6.16 -> v6.17。"""

import json
import os
import hashlib
from pathlib import Path


ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
ASR_PATH = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_21_语音稿.md'
TSV_PATH = ROOT / '04 分析与处理' / 'L21_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.16'
EXPECTED_BASE_SHA256 = '52af985769362557af7c3c1b71c3be735348b5edef77d03edb3106f30ddc1c14'
TARGET_VERSION = '6.17'
TARGET_DATE = '2026-09-04'
SOURCE_LECTURE = 21
RULES_TO_SKIP = {'如果是这样子'}
RULES_TO_DELETE = {'这个话'}
SAFE_CONTEXT_RULES = [
    {
        'from': (
            '他们都在说这个话，当我们一念不生的时候，其实我们自己也在说这个话。'
        ),
        'to': (
            '他们都在说此法，当我们一念不生的时候，其实我们自己也在说此法。'
        ),
        'priority': 90,
        'category': '心性见知',
        'context_anchored': True,
        'source_lecture': 1,
        'learned_version': TARGET_VERSION,
    },
]
POST_REPLACEMENT_RECOVERY_RULES = [
    {
        'from': '这一尊佛相取一个名字',
        'to': '这一尊佛像取一个名字',
        'priority': 60,
        'category': '上下文恢复',
        'context_anchored': True,
        'source_lecture': 21,
        'learned_version': TARGET_VERSION,
    },
    {
        'from': '佛相，心里在',
        'to': '佛像，心里在',
        'priority': 60,
        'category': '上下文恢复',
        'context_anchored': True,
        'source_lecture': 21,
        'learned_version': TARGET_VERSION,
    },
    {
        'from': '木雕的佛相',
        'to': '木雕的佛像',
        'priority': 60,
        'category': '上下文恢复',
        'context_anchored': True,
        'source_lecture': 21,
        'learned_version': TARGET_VERSION,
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
    if any(word in text for word in (
        '黄檗', '沩山', '仰山', '裴休', '百丈', '鹅王择乳', '宛陵录',
    )):
        return '公案专名'
    if any(word in text for word in (
        '自性', '本心', '佛性', '禅宗', '禅师', '法性', '真如', '无师',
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
    long_context_rules = 0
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
        if len(source) > 20:
            long_context_rules += 1
        candidates.append({
            'from': source,
            'to': target,
            'priority': priority_of(source_length),
            'category': classify(source, target, source_length),
            'context_anchored': True,
            'source_lecture': SOURCE_LECTURE,
            'learned_version': TARGET_VERSION,
        })
    return candidates, skipped_insert_delete, skipped_by_regression, long_context_rules


def write_json_atomically(path, data):
    temp_path = path.with_name(path.name + '.tmp')
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    os.replace(temp_path, path)


def sha256_of(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    version = dictionary.get('meta', {}).get('version')
    if version not in {EXPECTED_BASE_VERSION, TARGET_VERSION}:
        raise ValueError(
            f'升级基线必须是 v{EXPECTED_BASE_VERSION}，当前是 v{version}'
        )
    backup_path = DICT_PATH.with_suffix('.v6.16.bak.json')
    if version == TARGET_VERSION:
        if not backup_path.exists():
            raise ValueError('v6.17 重训需要现存的 v6.16 备份')
        if sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('v6.16 备份 SHA-256 异常，拒绝从陈旧备份重训')
        dictionary = json.loads(backup_path.read_text(encoding='utf-8'))
        version = dictionary.get('meta', {}).get('version')
        if version != EXPECTED_BASE_VERSION:
            raise ValueError('v6.16 备份版本异常，拒绝重训')
    elif sha256_of(DICT_PATH) != EXPECTED_BASE_SHA256:
        raise ValueError('当前 v6.16 基线 SHA-256 异常，拒绝升级')
    rules = dictionary.get('rules', [])
    if dictionary['meta'].get('total_entries') != len(rules):
        raise ValueError('词典 meta.total_entries 与 rules 实际条数不一致')
    if any(rule.get('source_lecture') == SOURCE_LECTURE for rule in rules):
        raise ValueError('v6.16 基线已含 L21 来源规则，拒绝重复叠加')

    asr = ASR_PATH.read_text(encoding='utf-8')
    (
        candidates,
        skipped_insert_delete,
        skipped_by_regression,
        long_context_rules,
    ) = load_candidates()
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        raise ValueError(f'{len(unresolved)} 条候选无法 literal 命中 L21 ASR')

    retained_rules = [rule for rule in rules if rule['from'] not in RULES_TO_DELETE]
    removed_rules = [rule for rule in rules if rule['from'] in RULES_TO_DELETE]
    if {rule['from'] for rule in removed_rules} != RULES_TO_DELETE:
        raise ValueError('待删除裸规则与 v6.16 基线不一致')
    retained = {rule['from']: rule for rule in retained_rules}
    if len(retained) != len(retained_rules):
        raise ValueError('v6.16 基线词典含重复 from')
    def source_transcript(lecture):
        base = ROOT / '02 语音稿' / f'黄檗祖师_宛陵录_{lecture}_语音稿'
        path = base.with_suffix('.txt')
        if not path.exists():
            path = base.with_suffix('.md')
        return path.read_text(encoding='utf-8')

    safe_unresolved = [
        rule for rule in SAFE_CONTEXT_RULES
        if rule['from'] not in source_transcript(rule['source_lecture'])
    ]
    if safe_unresolved:
        raise ValueError('替代历史裸规则的安全上下文无法命中来源讲次')
    additions = SAFE_CONTEXT_RULES + candidates + POST_REPLACEMENT_RECOVERY_RULES
    if len(additions) != len({rule['from'] for rule in additions}):
        raise ValueError('新增规则含重复 from')
    conflicts = [
        rule for rule in additions
        if rule['from'] in retained and retained[rule['from']]['to'] != rule['to']
    ]
    if conflicts:
        raise ValueError(f'{len(conflicts)} 条新增/恢复规则与 v6.16 词典目标冲突')
    new_rules = [rule for rule in additions if rule['from'] not in retained]
    if not backup_path.exists():
        backup_path.write_text(
            json.dumps(dictionary, ensure_ascii=False, indent=2) + '\n',
            encoding='utf-8',
        )

    dictionary['rules'] = retained_rules + new_rules
    dictionary['meta']['version'] = TARGET_VERSION
    dictionary['meta']['date'] = TARGET_DATE
    dictionary['meta']['total_entries'] = len(dictionary['rules'])
    dictionary['meta']['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L21 人工精校稿回流：新增 L21 上下文锚定规则 '
            f'{len(candidates)} 条；撤回历史裸规则 {len(removed_rules)} 条并以 '
            f'{len(SAFE_CONTEXT_RULES)} 条 L1 安全上下文替代；补入 '
            f'{len(POST_REPLACEMENT_RECOVERY_RULES)} 条 L21 高风险恢复规则；'
            f'过滤纯增删 {skipped_insert_delete} 块，'
            f'回归排除 {skipped_by_regression} 条；其中长上下文规则 '
            f'{long_context_rules} 条，均携带讲次与学习版本来源。'
        ),
    })
    write_json_atomically(DICT_PATH, dictionary)

    print(f'基线：v{EXPECTED_BASE_VERSION} / {len(rules)} 条')
    print(f'撤回历史裸规则：{len(removed_rules)} 条')
    print(f'补入安全上下文规则：{len(SAFE_CONTEXT_RULES)} 条')
    print(f'补入 L21 高风险恢复规则：{len(POST_REPLACEMENT_RECOVERY_RULES)} 条')
    print(f'新差分候选：{len(candidates)} 条（过滤纯增删 {skipped_insert_delete} 块）')
    print(f'长上下文规则（>20 字）：{long_context_rules} 条')
    l21_new_count = len([
        rule for rule in new_rules if rule.get('source_lecture') == SOURCE_LECTURE
    ])
    print(
        f'与 v6.16 已有规则复用：'
        f'{len(candidates) - (l21_new_count - len(POST_REPLACEMENT_RECOVERY_RULES))} 条'
    )
    print(
        f'新增 L21 规则：'
        f'{l21_new_count} 条（其中高风险恢复 3 条）'
    )
    print(f'完成：v{TARGET_VERSION} / {len(dictionary["rules"])} 条')
    print(f'备份：{backup_path}')


if __name__ == '__main__':
    main()

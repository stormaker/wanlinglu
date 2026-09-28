#!/usr/bin/env python3
"""L22 人工精校稿回流：v6.17 -> v6.18。"""

import csv
import hashlib
import json
import os
import re
import sys
from pathlib import Path


ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
ASR_PATH = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_22_语音稿.md'
GOLD_PATH = ROOT / '03 精校稿' / '黄檗祖师_宛陵录_22_精校稿.md'
TSV_PATH = ROOT / '04 分析与处理' / 'L22_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.17'
EXPECTED_BASE_SHA256 = 'dd039e639b5781224cf8b46d756a4149808dade2384919096bc017b09e483eb6'
EXPECTED_ASR_SHA256 = '93fb113dfc530f7a470128a689f41470c24ba7f1f39952fddf922b70bda76d21'
EXPECTED_GOLD_SHA256 = '5f149e5f9c8c2ea2298cffae9fd607a6cc07d2ef82ecbfe5adc2b7f4cf59d5e4'
EXPECTED_TSV_SHA256 = '197a90840dcc1ab632b1bea96ec0b4cb77b15482d8d2f7c3424cd32bfa4662c9'
TARGET_VERSION = '6.18'
TARGET_DATE = '2026-09-12'
SOURCE_LECTURE = 22

# 这些块只是人工稿的语气压缩、文风统一或对齐偏移，不当作 ASR 错误学习。
RULES_TO_SKIP = {
    '去相应。怎么去相应呢',
    '学的种种的知识和学问',
    '已经修到了什么都不执着了',
    '这样也不要执着',
    '们有很多的学法的人，修行的人',
    '修行人的一个大毛病',
    '那么真正的中道是什么呢？非有非空',
    '如果这样子的话，说明你还',
}

# 旧裸规则在 L2 恰好正确，但把 L22 的正常用词“脚印”误改为“嚼咽”。
# 撤回两条裸规则，用 L2 完整吃饭语境一次性恢复。
RULES_TO_DELETE = {'淹死', '脚印'}
SAFE_CONTEXT_RULES = [
    {
        'from': (
            '当我们在吃饭的时候，会不会在担心着我这口饭吃下去会不会淹死？'
            '当然也不会，这是自然的脚印而已。同样的道理'
        ),
        'to': (
            '当我们在吃饭的时候，会不会在担心着我这口饭吃下去会不会\u564e死，'
            '当然也不会，只是自然的嚼咽而已。同样的道理'
        ),
        'priority': 100,
        'category': '上下文恢复',
        'context_anchored': True,
        'source_lecture': 2,
        'learned_version': TARGET_VERSION,
    },
]

PUNCT_OR_SPACE = re.compile(r'[\s。，、；：？！“”‘’「」『』（）()【】《》〈〉—…·"\'\.]')


def sha256_of(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_training_inputs():
    expected = {
        ASR_PATH: EXPECTED_ASR_SHA256,
        GOLD_PATH: EXPECTED_GOLD_SHA256,
        TSV_PATH: EXPECTED_TSV_SHA256,
    }
    for path, digest in expected.items():
        if not path.exists() or sha256_of(path) != digest:
            raise ValueError(f'训练输入已变更或缺失：{path}')


def priority_of(source):
    # 按最终字面 from 的实际长度定优先级，避免“单字差分 + 长锚点”被裸规则抢先。
    source_length = len(PUNCT_OR_SPACE.sub('', source))
    if source_length >= 12:
        return 100
    if source_length >= 6:
        return 90
    if source_length >= 2:
        return 85
    return 80


def classify(source, target):
    text = source + target
    if any(word in text for word in (
        '黄檗', '沞山', '仰山', '裴休', '百丈', '赵州', '慧能', '弘忍', '宛陵录',
    )):
        return '公案专名'
    if any(word in text for word in (
        '自性', '本心', '佛性', '禅宗', '禅师', '法性', '真如', '无心', '妄想', '如来禅',
    )):
        return '心性见知'
    if priority_of(source) >= 90:
        return '经文整句'
    return '其他'


def load_candidates():
    candidates = []
    skipped_insert_delete = 0
    skipped_editorial = 0
    long_context_rules = 0
    seen = {}
    with TSV_PATH.open(encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle, delimiter='\t')
        expected_fields = {
            'len_a', 'len_g', 'anchored_from_clean', 'from_raw', 'to_punct', 'ctx'
        }
        if set(reader.fieldnames or ()) != expected_fields:
            raise ValueError(f'差分文件表头异常：{TSV_PATH}')
        for line_number, row in enumerate(reader, start=2):
            source_length = int(row['len_a'])
            target_length = int(row['len_g'])
            source = row['from_raw']
            target = row['to_punct']
            if source_length == 0 or target_length == 0:
                skipped_insert_delete += 1
                continue
            if not source or not target or source == target:
                continue
            if source in RULES_TO_SKIP:
                skipped_editorial += 1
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
                'priority': priority_of(source),
                'category': classify(source, target),
                'context_anchored': True,
                'source_lecture': SOURCE_LECTURE,
                'learned_version': TARGET_VERSION,
            })
    if skipped_editorial != len(RULES_TO_SKIP):
        raise ValueError('文风/对齐排除清单未完整命中 L22 差分')
    return candidates, skipped_insert_delete, skipped_editorial, long_context_rules


def source_transcript(lecture):
    base = ROOT / '02 语音稿' / f'黄檗祖师_宛陵录_{lecture}_语音稿'
    for suffix in ('.txt', '.md'):
        path = base.with_suffix(suffix)
        if path.exists():
            return path.read_text(encoding='utf-8')
    raise FileNotFoundError(f'缺少 L{lecture} 语音稿')


def gold_transcript(lecture):
    base = ROOT / '03 精校稿' / f'黄檗祖师_宛陵录_{lecture}_精校稿'
    for suffix in ('.md', '.txt'):
        path = base.with_suffix(suffix)
        if path.exists():
            return path.read_text(encoding='utf-8')
    raise FileNotFoundError(f'缺少 L{lecture} 人工精校稿')


def assert_candidate_scope(candidates):
    asr = ASR_PATH.read_text(encoding='utf-8')
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        raise ValueError(f'{len(unresolved)} 条候选无法 literal 命中 L22 ASR')
    cross_hits = []
    for lecture in range(1, SOURCE_LECTURE):
        transcript = source_transcript(lecture)
        for rule in candidates:
            if rule['from'] in transcript:
                cross_hits.append((lecture, rule['from']))
    if cross_hits:
        raise ValueError(f'L22 候选意外命中旧讲：{cross_hits[:3]}')


def load_base_dictionary():
    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    version = dictionary.get('meta', {}).get('version')
    backup_path = DICT_PATH.with_suffix('.v6.17.bak.json')
    if version == TARGET_VERSION:
        if not backup_path.exists() or sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('v6.18 重训需要完整且哈希匹配的 v6.17 备份')
        dictionary = json.loads(backup_path.read_text(encoding='utf-8'))
    elif version == EXPECTED_BASE_VERSION:
        if sha256_of(DICT_PATH) != EXPECTED_BASE_SHA256:
            raise ValueError('当前 v6.17 基线 SHA-256 异常，拒绝升级')
        if backup_path.exists() and sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('已有 v6.17 备份哈希异常，拒绝覆盖')
    else:
        raise ValueError(
            f'升级基线必须是 v{EXPECTED_BASE_VERSION}，当前是 v{version}'
        )
    if dictionary.get('meta', {}).get('version') != EXPECTED_BASE_VERSION:
        raise ValueError('v6.17 基线备份版本异常')
    return dictionary, backup_path


def write_json_atomically(path, data):
    temp_path = path.with_name(path.name + '.tmp')
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    os.replace(temp_path, path)


def assert_candidate_effects(dictionary, candidates):
    """Use the production engine to prove every curated L22 rule is reachable."""
    sys.path.insert(0, str(ROOT / '处理脚本和语料'))
    from asr_proofread import apply_rules

    revised, stats, _, _ = apply_rules(
        ASR_PATH.read_text(encoding='utf-8'), dictionary['rules']
    )
    candidate_indexes = {
        index for index, rule in enumerate(dictionary['rules'])
        if rule.get('source_lecture') == SOURCE_LECTURE
        and rule.get('learned_version') == TARGET_VERSION
    }
    missing_indexes = sorted(candidate_indexes - set(stats))
    missing_targets = [
        rule['to'] for rule in candidates if rule['to'] not in revised
    ]
    if len(candidate_indexes) != len(candidates):
        raise ValueError(
            f'L22 来源规则计数异常：{len(candidate_indexes)} != {len(candidates)}'
        )
    if missing_indexes or missing_targets:
        raise ValueError(
            f'L22 候选被旧规则遮蔽：未触发 {len(missing_indexes)} 条，'
            f'目标未兑现 {len(missing_targets)} 条'
        )


def main():
    verify_training_inputs()
    dictionary, backup_path = load_base_dictionary()
    sys.path.insert(0, str(ROOT / '处理脚本和语料'))
    from asr_proofread import validate_dict

    validate_dict(dictionary)
    rules = dictionary['rules']
    if any(rule.get('source_lecture') == SOURCE_LECTURE for rule in rules):
        raise ValueError('v6.17 基线已含 L22 来源规则，拒绝重复叠加')

    candidates, skipped_empty, skipped_editorial, long_rules = load_candidates()
    assert_candidate_scope(candidates)

    removed_rules = [rule for rule in rules if rule['from'] in RULES_TO_DELETE]
    if {rule['from'] for rule in removed_rules} != RULES_TO_DELETE:
        raise ValueError('待撤回裸规则与 v6.17 基线不一致')
    retained_rules = [rule for rule in rules if rule['from'] not in RULES_TO_DELETE]
    retained = {rule['from']: rule for rule in retained_rules}
    if len(retained) != len(retained_rules):
        raise ValueError('v6.17 基线词典含重复 from')

    safe_unresolved = [
        rule for rule in SAFE_CONTEXT_RULES
        if rule['from'] not in source_transcript(rule['source_lecture'])
    ]
    if safe_unresolved:
        raise ValueError('替代历史裸规则的 L2 安全上下文无法命中')
    safe_target_mismatches = [
        rule for rule in SAFE_CONTEXT_RULES
        if rule['to'] not in gold_transcript(rule['source_lecture'])
    ]
    if safe_target_mismatches:
        raise ValueError('安全上下文目标与来源讲次人工精校稿不一致')

    additions = SAFE_CONTEXT_RULES + candidates
    if len(additions) != len({rule['from'] for rule in additions}):
        raise ValueError('新增规则含重复 from')
    conflicts = [
        rule for rule in additions
        if rule['from'] in retained and retained[rule['from']]['to'] != rule['to']
    ]
    if conflicts:
        raise ValueError(f'{len(conflicts)} 条新规则与 v6.17 词典目标冲突')
    new_rules = [rule for rule in additions if rule['from'] not in retained]

    dictionary['rules'] = retained_rules + new_rules
    dictionary['meta']['version'] = TARGET_VERSION
    dictionary['meta']['date'] = TARGET_DATE
    dictionary['meta']['source'] = '黄檗祖师《宛陵录》第 1-22 讲 ASR 与人工精校差异归纳'
    dictionary['meta']['usage'] = (
        '按 priority 降序替换；同优先级时上下文锚定规则优先，'
        '锚定规则再按 from 长度降序，未标记历史规则保持词典顺序'
    )
    dictionary['meta']['total_entries'] = len(dictionary['rules'])
    dictionary['meta']['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L22 人工精校稿回流：新增 L22 字面上下文锚定规则 '
            f'{len(candidates)} 条；过滤纯增删 {skipped_empty} 块和人工顺稿/'
            f'对齐偏移 {skipped_editorial} 块；撤回泛化裸规则 '
            f'{len(removed_rules)} 条，用 {len(SAFE_CONTEXT_RULES)} 条 L2 完整吃饭语境'
            f'恢复；长上下文规则 {long_rules} 条。训练输入由 ASR/'
            'GOLD/TSV SHA-256 绑定，候选均字面命中 L22 且不命中 L1-21。'
        ),
    })
    validate_dict(dictionary)
    assert_candidate_effects(dictionary, candidates)

    if not backup_path.exists():
        backup_path.write_bytes(DICT_PATH.read_bytes())
    if sha256_of(backup_path) != EXPECTED_BASE_SHA256:
        raise ValueError('v6.17 备份写入后 SHA-256 校验失败')
    write_json_atomically(DICT_PATH, dictionary)
    reloaded = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    validate_dict(reloaded)

    print(f'基线：v{EXPECTED_BASE_VERSION} / {len(rules)} 条')
    print(f'撤回历史裸规则：{len(removed_rules)} 条')
    print(f'补入 L2 安全上下文：{len(SAFE_CONTEXT_RULES)} 条')
    print(f'新增 L22 规则：{len(candidates)} 条')
    print(f'过滤纯增删：{skipped_empty} 块')
    print(f'过滤人工顺稿/对齐偏移：{skipped_editorial} 块')
    print(f'长上下文规则（>20 字）：{long_rules} 条')
    print(f'完成：v{TARGET_VERSION} / {len(dictionary["rules"])} 条')
    print(f'备份：{backup_path}')


if __name__ == '__main__':
    main()

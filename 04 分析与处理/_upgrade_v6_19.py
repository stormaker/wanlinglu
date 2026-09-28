#!/usr/bin/env python3
"""L23 人工精校稿回流：v6.18 -> v6.19。"""

import csv
import hashlib
import json
import os
import re
import sys
from pathlib import Path


ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
ASR_PATH = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_23_语音稿.md'
GOLD_PATH = ROOT / '03 精校稿' / '黄檗祖师_宛陵录_23_精校稿.md'
TSV_PATH = ROOT / '04 分析与处理' / 'L23_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.18'
EXPECTED_BASE_SHA256 = '138d33c3d8506874e9fff7431bc1d32cd44a96390e4f99e170e3da0433fc48c1'
EXPECTED_ASR_SHA256 = 'bc55d65657440772403cb1deb29552838b993038c4a8ad0e44e93a9cb77b8da3'
EXPECTED_GOLD_SHA256 = 'a4fcd2024e5cfd9c91cdadc1533edf4924b9bfeb0a122d4a77782961b02dd487'
EXPECTED_TSV_SHA256 = 'f21dfab2e93022ab0c5896655b91dfac651952b2403575acca1627cdd745a416'
TARGET_VERSION = '6.19'
TARGET_DATE = '2026-09-18'
SOURCE_LECTURE = 23

# 这些双向块只是在人工稿中压缩口语、调整语气或统一文风，不作为 ASR 错误学习。
RULES_TO_SKIP = {
    '了很多年。但是他心里始终藏着',
    '暗的，满身都是业障，烦恼重重',
    '所以祖师他早就直白的告诉过，法',
    '有的。因为这全部都是我们',
    '这层分别和存在',
    '即使你修行修得最勤快，读经读的最多，也永远',
    '而已，所以也根本用不着我们刻意去除',
    '缘起现象，它原本它就是没有',
    '是说从前他是有的，现',
    '我们不要去执着于一切法，也',
    '之佛法。但是我们有很多人的修行。他们要么在执',
    '祖师他接着说，忽',
    '我们再去看当下的一个念头，现在',
    '这样子看看。看似当下是有的，有这么一',
    '现前的时候，我们最容易平时最容易犯的有两个毛病',
    '那也只是他暂时的压制了这',
}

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
        '黄檗', '断际', '宝志公', '宛陵录', '阳焰', '裴休', '祖师',
    )):
        return '公案专名'
    if any(word in text for word in (
        '自性', '本心', '佛性', '禅宗', '法性', '真如', '无心', '妄想',
        '无住', '见性', '生灭', '凡圣', '迷悟',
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
        raise ValueError('文风排除清单未完整命中 L23 差分')
    return candidates, skipped_insert_delete, skipped_editorial, long_context_rules


def source_transcript(lecture):
    base = ROOT / '02 语音稿' / f'黄檗祖师_宛陵录_{lecture}_语音稿'
    for suffix in ('.txt', '.md'):
        path = base.with_suffix(suffix)
        if path.exists():
            return path.read_text(encoding='utf-8')
    raise FileNotFoundError(f'缺少 L{lecture} 语音稿')


def assert_candidate_scope(candidates):
    asr = ASR_PATH.read_text(encoding='utf-8')
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        raise ValueError(f'{len(unresolved)} 条候选无法 literal 命中 L23 ASR')
    cross_hits = []
    for lecture in range(1, SOURCE_LECTURE):
        transcript = source_transcript(lecture)
        for rule in candidates:
            if rule['from'] in transcript:
                cross_hits.append((lecture, rule['from']))
    if cross_hits:
        raise ValueError(f'L23 候选意外命中旧讲：{cross_hits[:3]}')


def load_base_dictionary():
    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    version = dictionary.get('meta', {}).get('version')
    backup_path = DICT_PATH.with_suffix('.v6.18.bak.json')
    if version == TARGET_VERSION:
        if not backup_path.exists() or sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('v6.19 重训需要完整且哈希匹配的 v6.18 备份')
        dictionary = json.loads(backup_path.read_text(encoding='utf-8'))
    elif version == EXPECTED_BASE_VERSION:
        if sha256_of(DICT_PATH) != EXPECTED_BASE_SHA256:
            raise ValueError('当前 v6.18 基线 SHA-256 异常，拒绝升级')
        if backup_path.exists() and sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('已有 v6.18 备份哈希异常，拒绝覆盖')
    else:
        raise ValueError(f'升级基线必须是 v{EXPECTED_BASE_VERSION}，当前是 v{version}')
    return dictionary, backup_path


def write_json_atomically(path, data):
    temp_path = path.with_name(path.name + '.tmp')
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    os.replace(temp_path, path)


def assert_candidate_effects(dictionary, candidates):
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
    missing_targets = [rule['to'] for rule in candidates if rule['to'] not in revised]
    if len(candidate_indexes) != len(candidates):
        raise ValueError(
            f'L23 来源规则计数异常：{len(candidate_indexes)} != {len(candidates)}'
        )
    if missing_indexes or missing_targets:
        raise ValueError(
            f'L23 候选被旧规则遮蔽：未触发 {len(missing_indexes)} 条，'
            f'目标未兑现 {len(missing_targets)} 条'
        )


def main():
    verify_training_inputs()
    dictionary, backup_path = load_base_dictionary()
    sys.path.insert(0, str(ROOT / '处理脚本和语料'))
    from asr_proofread import validate_dict

    validate_dict(dictionary)
    base_rules = dictionary['rules']
    if any(rule.get('source_lecture') == SOURCE_LECTURE for rule in base_rules):
        raise ValueError('v6.18 基线已含 L23 来源规则，拒绝重复叠加')

    candidates, skipped_empty, skipped_editorial, long_rules = load_candidates()
    assert_candidate_scope(candidates)
    retained = {rule['from']: rule for rule in base_rules}
    if len(retained) != len(base_rules):
        raise ValueError('v6.18 基线词典含重复 from')
    conflicts = [
        rule for rule in candidates
        if rule['from'] in retained and retained[rule['from']]['to'] != rule['to']
    ]
    if conflicts:
        raise ValueError(f'{len(conflicts)} 条新规则与 v6.18 词典目标冲突')
    new_rules = [rule for rule in candidates if rule['from'] not in retained]

    dictionary['rules'] = base_rules + new_rules
    dictionary['meta']['version'] = TARGET_VERSION
    dictionary['meta']['date'] = TARGET_DATE
    dictionary['meta']['source'] = '黄檗祖师《宛陵录》第 1-23 讲 ASR 与人工精校差异归纳'
    dictionary['meta']['total_entries'] = len(dictionary['rules'])
    dictionary['meta']['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L23 人工精校稿回流：新增 L23 字面上下文锚定规则 {len(new_rules)} 条；'
            f'过滤纯增删 {skipped_empty} 块和人工顺稿/文风统一 {skipped_editorial} 块；'
            f'长上下文规则 {long_rules} 条。训练输入由 ASR/GOLD/TSV SHA-256 绑定，'
            '候选均字面命中 L23 且不命中 L1-22。'
        ),
    })
    validate_dict(dictionary)
    assert_candidate_effects(dictionary, candidates)

    if not backup_path.exists():
        backup_path.write_bytes(DICT_PATH.read_bytes())
    if sha256_of(backup_path) != EXPECTED_BASE_SHA256:
        raise ValueError('v6.18 备份写入后 SHA-256 校验失败')
    write_json_atomically(DICT_PATH, dictionary)
    reloaded = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    validate_dict(reloaded)

    print(f'基线：v{EXPECTED_BASE_VERSION} / {len(base_rules)} 条')
    print(f'新增 L23 规则：{len(new_rules)} 条')
    print(f'过滤纯增删：{skipped_empty} 块')
    print(f'过滤人工顺稿/文风统一：{skipped_editorial} 块')
    print(f'长上下文规则（>20 字）：{long_rules} 条')
    print(f'完成：v{TARGET_VERSION} / {len(dictionary["rules"])} 条')
    print(f'备份：{backup_path}')


if __name__ == '__main__':
    main()

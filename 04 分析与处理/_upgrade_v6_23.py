#!/usr/bin/env python3
"""L27 人工反馈规则学习：v6.22 -> v6.23；默认预检，--apply 原子升级。

复用生产替换及历史指标；已审阅决策表也是固定哈希输入。
学习效果为本讲拟合，不能用来预测 L28 准确率。
"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from _upgrade_v6_21 import classify, priority_of, sha256_of, write_json_atomically
from _residual import load_pair, residual_pairs, is_hc, normalize
from _rule_audit import judge_occurrences
from asr_proofread import apply_rules, validate_dict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '04 分析与处理'
DICT = ROOT / '处理脚本和语料/宁波口音佛教讲经_ASR词典.json'
BACKUP = DICT.with_suffix('.v6.22.bak.json')
BASE_HASH = '8f8015f15296d44a0fa2de0b095769e5382522cdd36b175561ebd05385b35ce2'
HASHES = {
    '02 语音稿/黄檗祖师_宛陵录_27_语音稿.md': '819e1aa6ff4c31544058525a60435ddbcf294745cb842e71c03f14e9bccef806',
    '03 精校稿/黄檗祖师_宛陵录_27_精校稿.md': '20e46921d0d669599d4e2343e649c4dc2f9bc6880611336f0fd62482f91cacc6',
    '04 分析与处理/L27_整列差分.tsv': 'b6469f91ad7ad0a808a19a4bb07ef82bf3be6cd690aee8012cedde3f76c0ddb9',
    '04 分析与处理/L27_规则学习决策.tsv': '66e8c46ea948afe26c614a65612200f4ed7cbb2e5c8c705f78d1ca0195ea5cac',
}
GENERAL = [
    ('大伯涅盘经', '大般涅槃经'),
    ('虚空幢菩萨', '虚空藏菩萨'), ('无分别制', '无分别智'),
    ('无分别知', '无分别智'), ('以患除患', '以幻除幻'),
    ('千千奇百挂', '千奇百怪'),
]


def check_inputs():
    for name, digest in HASHES.items():
        if sha256_of(ROOT / name) != digest:
            raise ValueError(f'训练输入或审阅决策已变更：{name}')


def metric(asr, gold, rules):
    ratio, blocks, count, residuals, _, _ = residual_pairs(asr, gold, rules)
    return [ratio, blocks, sum(is_hc(a, g) for a, g, _ in residuals), count]


def check_live_dictionary(initial_hash, candidate):
    """拒绝回归期间的变化，以及对同版本词典的后续人工修订。"""
    current_bytes = DICT.read_bytes()
    if hashlib.sha256(current_bytes).hexdigest() != initial_hash:
        raise ValueError('回归期间活动词典已变更；拒绝覆盖')
    current = json.loads(current_bytes)
    if current['meta']['version'] == '6.23' and current != candidate:
        raise ValueError('活动 v6.23 含后续修订；拒绝覆盖')


def build_rules(base, pairs):
    rules = list(base['rules'])
    present = {r['from']: r['to'] for r in rules}
    learned = []
    with (OUT / 'L27_整列差分.tsv').open() as handle:
        raw_rows = list(csv.DictReader(handle, delimiter='\t'))
    with (OUT / 'L27_规则学习决策.tsv').open() as handle:
        decisions = list(csv.DictReader(handle, delimiter='\t'))
    if len(raw_rows) != len(decisions):
        raise ValueError('差分与审阅决策条数不一致')
    for line, (raw, row) in enumerate(zip(raw_rows, decisions), 2):
        source, target = row['from'], row['to']
        if int(row['差分行号']) != line or source != raw['from_raw']:
            raise ValueError(f'差分与决策来源不一致：{line}')
        if row['决策'] != '学习':
            continue
        if not int(raw['len_a']) or not int(raw['len_g']):
            raise ValueError(f'禁止学习纯增删：{line}')
        if source not in pairs[27][0]:
            raise ValueError(f'ASR 无字面命中：{line}')
        if not target or normalize(target) not in normalize(pairs[27][1]):
            raise ValueError(f'目标不是人工稿连续片段：{line}')
        if any(source in a for n, (a, _) in pairs.items() if n != 27):
            raise ValueError(f'旧讲来源冲突：{line}')
        if source in present:
            raise ValueError(f'来源已存在：{line}')
        learned.append({
            'from': source, 'to': target, 'priority': priority_of(source),
            'category': classify(source, target), 'context_anchored': True,
            'source_lecture': 27, 'learned_version': '6.23',
        })
        present[source] = target
    rules += learned
    general = []
    for source, target in GENERAL:
        if source in present or source not in pairs[27][0]:
            raise ValueError(f'通用来源重复或缺失：{source}')
        if any(source in normalize(g) for n, (_, g) in pairs.items() if n != 19):
            raise ValueError(f'通用原形存在于人工稿：{source}')
        if target not in normalize(pairs[27][1]):
            raise ValueError(f'通用目标未获人工稿支持：{target}')
        help_count, harm, unknown = judge_occurrences(
            normalize(pairs[27][0]), normalize(pairs[27][1]), source, target)
        if harm:
            raise ValueError(f'通用规则局部误伤：{source}')
        rule = {
            'from': source, 'to': target, 'priority': 95 if '经' in source else 85,
            'category': classify(source, target), 'source_lecture': 27,
            'learned_version': '6.23',
            'warning': 'L27 术语音误推广；新讲首次命中须按原始上下文及经文复核',
            'audit': {'help': help_count, 'harm': harm, 'unknown': unknown,
                      'lectures': 'L27 原始局部上下文；L1-27 人工稿原形排查（排除 L19）',
                      'version': '6.23'},
        }
        if apply_rules('新语境：' + source + '。', [rule])[0] != '新语境：' + target + '。':
            raise ValueError('通用规则独立触发失败')
        general.append(rule)
    rules += general
    # 在完整词典中验证迁移，防止旧短规则提前吃掉来源。
    for index in range(len(rules) - len(general), len(rules)):
        rule = rules[index]
        revised, hits, _, _ = apply_rules('新语境：' + rule['from'] + '。', rules)
        if revised != '新语境：' + rule['to'] + '。' or index not in hits:
            raise ValueError(f'通用规则在完整生产词典中不可达：{rule["from"]}')
    _, stats, _, _ = apply_rules(pairs[27][0], rules)
    silent = [r['from'] for i, r in enumerate(rules) if i >= len(base['rules'])
              and r.get('context_anchored') and i not in stats]
    if silent:
        raise ValueError(f'新锚定规则生产不可达：{silent}')
    return rules, learned, general, Counter(r['决策'] for r in decisions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    check_inputs()
    live_bytes = DICT.read_bytes()
    live_hash = hashlib.sha256(live_bytes).hexdigest()
    live = json.loads(live_bytes)
    if live['meta']['version'] not in {'6.22', '6.23'}:
        raise ValueError('活动词典版本不支持；禁止覆盖更新版本')
    base_path = BACKUP if live['meta']['version'] == '6.23' else DICT
    if sha256_of(base_path) != BASE_HASH:
        raise ValueError('v6.22 基线哈希不匹配')
    if BACKUP.exists() and sha256_of(BACKUP) != BASE_HASH:
        raise ValueError('备份冲突')
    base = json.loads(base_path.read_text())
    validate_dict(base)
    pairs = {n: load_pair(n) for n in range(1, 28)}
    rules, learned, general, decisions = build_rules(base, pairs)
    before, after, output_hashes = {}, {}, {}
    for n, (asr, gold) in pairs.items():
        before[n], after[n] = metric(asr, gold, base['rules']), metric(asr, gold, rules)
        b, a = before[n], after[n]
        if a[0] < b[0] - 1e-12 or a[1] > b[1] or a[2] > b[2]:
            raise ValueError(f'L{n} 回归退化：{b} -> {a}')
        old, new = apply_rules(asr, base['rules'])[0], apply_rules(asr, rules)[0]
        if n != 27 and old != new:
            raise ValueError(f'L{n} 旧讲输出改变')
        output_hashes[n] = {key: hashlib.sha256(value.encode()).hexdigest()
                            for key, value in [('before', old), ('after', new)]}
    if after[27][0] <= before[27][0]:
        raise ValueError('L27 未改善')
    base['rules'] = rules
    base['meta'].update(version='6.23', date='2026-10-15', total_entries=len(rules),
                        source='黄檗祖师《宛陵录》第 1-27 讲 ASR 与人工精校差异归纳')
    base['meta']['changelog'].append({
        'version': '6.23', 'date': '2026-10-15',
        'note': f'L27 回流 {len(learned)} 条锚定 + {len(general)} 条带复核提醒的术语规则；'
                '绑定人工审阅决策哈希，校验目标人工稿连续片段及生产触发；'
                'L1-26 输出逐字不变，L1-27 三项指标无退化。',
    })
    validate_dict(base)
    check_inputs()  # 长回归结束后再次确认输入未被改动
    check_live_dictionary(live_hash, base)
    result = {
        'base_version': '6.22', 'target_version': '6.23', 'base_sha256': BASE_HASH,
        'training_hashes': HASHES, 'learned': len(learned), 'general': general,
        'decisions': dict(decisions), 'total': len(rules), 'before': before, 'after': after,
        'old_outputs_identical': True, 'output_hashes': output_hashes,
        'L19_note': 'ASR 与 L21 相同；仅作回归保持门禁，非准确率证据',
    }
    write_json_atomically(OUT / 'L27_v6.23回归指标.json', result)
    if args.apply:
        check_live_dictionary(live_hash, base)
        if BACKUP.exists() and sha256_of(BACKUP) != BASE_HASH:
            raise ValueError('备份冲突')
        if not BACKUP.exists():
            BACKUP.write_bytes(base_path.read_bytes())
        write_json_atomically(DICT, base)
        validate_dict(json.loads(DICT.read_text()))
    for n in pairs:
        print(f'L{n}: {before[n]} -> {after[n]}')
    print(f'新增锚定 {len(learned)} + 通用 {len(general)}，总数 {len(rules)}；'
          + ('已升级' if args.apply else '预检通过'))


if __name__ == '__main__':
    main()

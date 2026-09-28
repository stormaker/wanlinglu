#!/usr/bin/env python3
"""
非锚定规则精度审计 — 用全部人工精校稿给每条裸规则打分

对每条在 L1..N 中实际触发的非锚定规则：
  1. 去掉该规则跑生产 apply_rules()，得到"未替换"的自动稿
  2. 归一化后逐处定位 from，取两侧 4/3/2 字上下文
  3. 若 左+to+右 出现在人工稿而 左+from+右 不出现 → 正确（help）
     若 左+from+右 出现在人工稿而 左+to+右 不出现 → 误伤（harm）
     其余 → 无法判定（unknown，多为讲者口语被人工改写）

用法：
    python3 _rule_audit.py              # 审计全部精校稿，导出 规则精度审计.tsv
    python3 _rule_audit.py --skip 19    # 排除输入身份异常的讲次（可多次给出）

说明：SequenceMatcher 的 autojunk 会让整讲相似度对单字替换非常嘈杂，
因此逐规则取舍以本工具的局部判定为准，整讲相似度只做最终回归门禁。
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
OUT_PATH = ROOT / '04 分析与处理' / '规则精度审计.tsv'
sys.path.insert(0, str(ROOT / '处理脚本和语料'))
sys.path.insert(0, str(ROOT / '04 分析与处理'))
from asr_proofread import apply_rules  # noqa: E402
from _residual import DICT_PATH, GOLD_DIR, load_pair, normalize  # noqa: E402

CONTEXT_WIDTHS = (4, 3, 2)


def available_lectures(skip=()):
    lectures = []
    for n in range(1, 100):
        if n in skip:
            continue
        if (GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.txt').exists() or \
           (GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.md').exists():
            lectures.append(n)
    return lectures


def judge_occurrences(text, gold, source, target):
    """返回 (help, harm, unknown)；text 为未应用本规则的归一化自动稿。"""
    helped = harmed = unknown = 0
    start = 0
    while True:
        position = text.find(source, start)
        if position < 0:
            break
        start = position + max(1, len(source))
        verdict = None
        for width in CONTEXT_WIDTHS:
            left = text[max(0, position - width):position]
            right = text[position + len(source):position + len(source) + width]
            good = (left + target + right) in gold
            bad = (left + source + right) in gold
            if good != bad:
                verdict = 'help' if good else 'harm'
                break
        if verdict == 'help':
            helped += 1
        elif verdict == 'harm':
            harmed += 1
        else:
            unknown += 1
    return helped, harmed, unknown


def audit(rules, lectures):
    pairs = {n: load_pair(n) for n in lectures}
    golds = {n: normalize(pairs[n][1]) for n in lectures}
    triggered = {}
    for n in lectures:
        _, stats, _, _ = apply_rules(pairs[n][0], rules)
        for index in stats:
            if not rules[index].get('context_anchored'):
                triggered.setdefault(index, []).append(n)
    results = []
    for index, hit_lectures in sorted(triggered.items()):
        rule = rules[index]
        source = normalize(rule['from'])
        target = normalize(rule['to'])
        if not source or source == target:
            continue
        without = rules[:index] + rules[index + 1:]
        per_lecture = {}
        for n in hit_lectures:
            revised, _, _, _ = apply_rules(pairs[n][0], without)
            per_lecture[n] = judge_occurrences(
                normalize(revised), golds[n], source, target
            )
        results.append({
            'index': index,
            'rule': rule,
            'help': sum(v[0] for v in per_lecture.values()),
            'harm': sum(v[1] for v in per_lecture.values()),
            'unknown': sum(v[2] for v in per_lecture.values()),
            'per_lecture': per_lecture,
        })
    return results


def main():
    skip = set()
    args = sys.argv[1:]
    while args:
        flag = args.pop(0)
        if flag == '--skip' and args:
            skip.add(int(args.pop(0)))
    rules = json.loads(DICT_PATH.read_text(encoding='utf-8'))['rules']
    lectures = available_lectures(skip)
    results = audit(rules, lectures)
    results.sort(key=lambda r: (r['help'] - r['harm'], -r['harm']))
    with OUT_PATH.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle, delimiter='\t')
        writer.writerow(['index', 'from', 'to', 'priority', 'warning',
                         'help', 'harm', 'unknown', 'per_lecture(help/harm/unk)'])
        for r in results:
            per = ' '.join(
                f'L{n}:{h}/{b}/{u}' for n, (h, b, u) in sorted(r['per_lecture'].items())
            )
            writer.writerow([r['index'], r['rule']['from'], r['rule']['to'],
                             r['rule']['priority'], int(bool(r['rule'].get('warning'))),
                             r['help'], r['harm'], r['unknown'], per])
    harmful = [r for r in results if r['harm'] > 0]
    net = [r for r in results if r['harm'] > r['help']]
    print(f'审计讲次：{lectures}')
    print(f'审计规则：{len(results)} 条；存在误伤 {len(harmful)} 条；净误伤 {len(net)} 条')
    print(f'✓ 已导出：{OUT_PATH}')


if __name__ == '__main__':
    main()

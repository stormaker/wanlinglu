#!/usr/bin/env python3
"""L30 人工反馈候选审阅；不自动学习纯增删及编辑性改写。"""
import csv
from pathlib import Path
from _residual import normalize, load_pair

OUT = Path(__file__).resolve().parent
EDITORIAL = {15,17,25,36,41,49,54,66,67,68,74,81,89,90,94,95,96,97,
             99,103,108,113,116,117,121,123,128,129,133,138,139,142,146,
             149,162,167,172,182,187,190,191,194,203,205,207,208,211,216,
             217,219,227,231,233,240,242,243}
OVERRIDES = {
    70: '祖师说，有这样的',
    98: '亦云灵台。就是说',
    119: '他的名号叫净名。',
    120: '在《入不二法门品》当中，当时',
    131: '赞叹他是真实的不二法门呢？',
    132: '师云：不二法门，即你本心也。说与不说，即有起灭。祖师在这个地',
    174: '这也不叫默然；如果用禅定压住这个念头生起来，那也不叫作默然。',
    175: '维摩诘居士他在表的这个默然，不说话、闭嘴，它是他自证的一个默然。因为他在',
    180: '故文殊赞叹。',
    181: '维摩诘居士在前面，他有这一个真正的默然，所以文殊',
}


def main():
    import json
    path = OUT.parent / '处理脚本和语料/宁波口音佛教讲经_ASR词典.json'
    base = json.loads(path.read_text())
    if base['meta']['version'] == '6.26':
        base = json.loads(path.with_suffix('.v6.25.bak.json').read_text())
    present = {r['from'] for r in base['rules']}
    pairs = {n: load_pair(n) for n in range(1,31)}
    with (OUT / 'L30_整列差分.tsv').open() as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    with (OUT / 'L30_规则学习决策.tsv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, delimiter='\t')
        writer.writerow(['差分行号','决策','from','to','理由'])
        for line,row in enumerate(rows,2):
            s,t = row['from_raw'],OVERRIDES.get(line,row['to_punct'])
            reason = ''
            if not int(row['len_a']) or not int(row['len_g']): reason='纯增删/人工删改，不学习'
            elif line in EDITORIAL: reason='代词/语法/口语顺稿/编辑选择，不推广'
            elif s not in pairs[30][0]: reason='ASR无连续字面来源'
            elif normalize(t) not in normalize(pairs[30][1]): reason='目标非人工稿连续片段'
            elif any(s in a for n,(a,_) in pairs.items() if n!=30): reason='旧讲来源冲突'
            elif s in present: reason='来源重复或旧词典已覆盖'
            decision='排除' if reason else '学习'
            if not reason: present.add(s)
            writer.writerow([line,decision,s,t,reason or '人工稿支持的上下文ASR音误；双侧锚定'])


if __name__ == '__main__':
    main()

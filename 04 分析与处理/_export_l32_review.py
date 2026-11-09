#!/usr/bin/env python3
"""导出当前词典的 L32 残差供复核；不写人工稿。"""
import csv
import json
from pathlib import Path
from _residual import residual_pairs, is_hc
from _prepare_l32_decisions import load_l32_pairs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '04 分析与处理'

def main():
    dictionary = json.loads((ROOT / '处理脚本和语料/宁波口音佛教讲经_ASR词典.json').read_text())
    asr, gold = load_l32_pairs()[32]
    _, _, _, pairs, _, _ = residual_pairs(asr, gold, dictionary['rules'])
    version = dictionary['meta']['version']
    with (OUT / f'L32_v{version}残差复核.tsv').open('w', newline='') as handle:
        writer = csv.writer(handle, delimiter='\t')
        writer.writerow(['自动稿片段', '人工稿片段', '上下文', '高置信候选'])
        for a, g, context in pairs:
            writer.writerow([a, g, context, int(is_hc(a, g))])

if __name__ == '__main__':
    main()

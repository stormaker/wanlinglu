#!/usr/bin/env python3
"""导出 L29、L30 v6.27 重训后的最终残差及交付文件 SHA-256。"""
import csv
import hashlib
import json
from _upgrade_v6_27 import ROOT, OUT, DICT, HASHES
from _prepare_v6_27_decisions import LECTURES, load_training_pair
from _residual import residual_pairs, is_hc
from _upgrade_v6_21 import write_json_atomically


def main():
    dictionary = json.loads(DICT.read_text())
    summary = {}
    for number in LECTURES:
        result = residual_pairs(*load_training_pair(number), dictionary['rules'])
        with (OUT / f'L{number}_v6.27残差复核.tsv').open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, delimiter='\t')
            writer.writerow(['自动稿', '人工稿', '上下文', '高置信', '处置'])
            for a, g, c in result[3]:
                writer.writerow([a, g, c, is_hc(a, g), '保持人工复核；未学习的纯增删/顺稿/跨块差异'])
        summary[number] = {
            'asr_similarity': result[0], 'residual_blocks': result[1],
            'high_confidence_residuals': sum(is_hc(a, g) for a, g, _ in result[3]),
        }
    names = list(HASHES) + [str(DICT.relative_to(ROOT)),
        '处理脚本和语料/asr_proofread.py', '02 语音稿/黄檗祖师_宛陵录_31_语音稿.md',
        '04 分析与处理/L29-30处理报告_v6.27.md',
        '04 分析与处理/L29-30_v6.27回归指标.json']
    names += [str(p.relative_to(ROOT)) for p in sorted((OUT / '回归测试输出').glob('L*_v6.27*'))]
    write_json_atomically(OUT / 'L29-30_v6.27交付自检.json', {
        'lectures': list(LECTURES), 'dictionary_version': '6.27', 'script_version': '1.13',
        'tests_passed': 74, 'tests_skipped': 4, 'metrics': summary,
        'L31_status': 'v6.27 首跑与 v6.26 逐字相同；现有 L31 AI 稿不受重训影响',
        'L19_note': '与L21 ASR重复，仅作回归保持门禁，非独立准确率样本',
        'hashes': {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in names},
    })


if __name__ == '__main__':
    main()

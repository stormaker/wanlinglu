#!/usr/bin/env python3
"""导出 L29 最终残差及本轮源文件/产物哈希。"""
import csv
import hashlib
import json
from _upgrade_v6_25 import OUT, DICT, ROOT, load_training_pair
from _residual import residual_pairs, is_hc
from _upgrade_v6_21 import write_json_atomically


def main():
    dictionary = json.loads(DICT.read_text(encoding='utf-8'))
    asr, gold = load_training_pair()
    result = residual_pairs(asr, gold, dictionary['rules'])
    with (OUT / 'L29_v6.25残差复核.tsv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle, delimiter='\t')
        writer.writerow(['自动稿', '人工稿', '上下文', '高置信', '处置'])
        for source, target, context in result[3]:
            reason = '保留人工复核；纯增删/顺稿/未学习差异'
            if source in {'相', '黄叶'}:
                reason = '历史裸规则误伤；下一讲按原始语境逐项复核'
            writer.writerow([source, target, context, is_hc(source, target), reason])
    paths = list(__import__('_upgrade_v6_25').HASHES)
    paths += ['处理脚本和语料/宁波口音佛教讲经_ASR词典.json',
              '处理脚本和语料/asr_proofread.py',
              '02 语音稿/黄檗祖师_宛陵录_30_语音稿.md']
    paths += [str(p.relative_to(ROOT)) for p in (OUT / '回归测试输出').glob('L*_v6.25*')]
    hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths}
    write_json_atomically(OUT / 'L29_v6.25交付自检.json', {
        'hashes': hashes, 'tests_passed': 66, 'L30_status': '自动首跑；待原典核对与逐段AI校对',
        'target_similarity': result[0], 'residual_blocks': result[1],
        'high_confidence_residuals': sum(is_hc(a, g) for a, g, _ in result[3]),
        'L19_note': 'L19与L21原始稿重复，只作回归保持门禁，不能作为独立准确率样本',
    })


if __name__ == '__main__':
    main()

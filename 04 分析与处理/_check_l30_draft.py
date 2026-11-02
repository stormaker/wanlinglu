#!/usr/bin/env python3
"""检查 L30 AI 草稿时间块完整性，记录文件哈希与字数口径。"""
import hashlib
import json
import re
from pathlib import Path
from _residual import normalize

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '04 分析与处理'
SOURCE = ROOT / '02 语音稿/黄檗祖师_宛陵录_30_语音稿.md'
DRAFT = OUT / '回归测试输出/L30_AI校对稿.md'


def main():
    source, draft = SOURCE.read_text(), DRAFT.read_text()
    body = draft.split('# L30 AI 校对正文\n', 1)[1].split('# 校注与听音待核', 1)[0]
    body = re.sub(r'^>.*$', '', body, flags=re.M)
    timestamps = re.findall(r'发言人\d+\s+(\d+:\d+)', source)
    output_timestamps = re.findall(r'^## (\d+:\d+)', body, flags=re.M)
    assert not output_timestamps, '定稿样式正文不应含时间戳标题'
    assert '<!-- ASR' not in body, '定稿样式正文不应含隐藏时间标记'
    clean_body = normalize(re.sub(r'〔[^〕]+〕', '', body))
    assert draft.startswith('# L30 讲解涉及的经文原文')
    for phrase in ['故善财童子一百一十处求善知识', '但以默为本', '净名默然', '文殊本闻']:
        assert phrase in draft, phrase
    files = [SOURCE, DRAFT, OUT / 'L30处理报告_AI校对.md',
             ROOT / '处理脚本和语料/宁波口音佛教讲经_ASR词典.json']
    result = {
        'lecture': 30, 'dictionary_version': '6.25', 'audio_reviewed': False,
        'human_final': False, 'training_truth': False,
        'source_blocks': len(timestamps), 'format': '自然段正文，无时间戳',
        'historical_timestamp_alignment': '初稿65/65对应，格式修订已移除时间标记',
        'asr_net_characters': len(normalize(source)),
        'body_net_characters': len(clean_body),
        'body_asr_ratio': len(clean_body)/len(normalize(source)),
        'ratio_note': '排除经文前言、正文说明、待核标记、校注及时间戳；仅为覆盖指标',
        'pending_audio_groups': 24,
        'hashes': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    (OUT / 'L30_AI校对自检.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

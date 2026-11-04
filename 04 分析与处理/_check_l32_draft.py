#!/usr/bin/env python3
"""检查 L32 自然段 AI 稿结构、净字数、引文及最终文件哈希。"""
import hashlib
import json
import re
from pathlib import Path
from _residual import normalize

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '04 分析与处理'
SOURCE = ROOT / '02 语音稿/黄檗祖师_宛陵录_32_语音稿.md'
DRAFT = OUT / '回归测试输出/L32_AI校对稿.md'


def main():
    source, draft = SOURCE.read_text(), DRAFT.read_text()
    body = draft.split('# L32 AI 校对正文', 1)[1].split('# 校注与听音待核', 1)[0]
    body = re.sub(r'^>.*$', '', body, flags=re.M)
    assert draft.startswith('# L32 讲解涉及的经文原文')
    assert not re.search(r'\d+:\d+|<!-- ASR|发言人\d',body), '正文含时间标记'
    for term in ['如我昔为歌利王割截身体', '仙人者，即是你心', '不守王位，谓之贪利',
                 '与歌利王何别', '唤作节节支解', '无生见、忍辱解、无求解',
                 '出头来觅个甚么', '五百岁中不得授记', '不失有为，不取菩提',
                 '了世非世', '无一法可得', '当知犹是仙人', '实无少法可得']:
        assert term in body, term
    net_source = len(normalize(source))
    net_body = len(normalize(re.sub(r'〔[^〕]*〕', '', body)))
    assert 0.93 < net_body/net_source < 1.05, '净字数异常；检查遗漏或扩写'
    files = [SOURCE, DRAFT, OUT/'L32处理报告_AI校对.md',
             ROOT/'处理脚本和语料/宁波口音佛教讲经_ASR词典.json']
    result = {
        'lecture':32, 'dictionary_version':'6.28', 'audio_reviewed':False,
        'human_final':False, 'training_truth':False,
        'source_blocks':len(re.findall(r'发言人\d+\s+\d+:\d+',source)),
        'format':'自然段、正文无时间戳、经文置顶',
        'asr_net_characters':net_source, 'body_net_characters':net_body,
        'body_asr_ratio':net_body/net_source,
        'coverage_note':'净字数与关键句仅作文本完整性辅助检查，不代表转写准确率或听音完成',
        'pending_audio_groups':35,
        'hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    (OUT/'L32_AI校对自检.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()

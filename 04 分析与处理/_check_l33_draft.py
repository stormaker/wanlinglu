#!/usr/bin/env python3
"""L33 AI稿文本完整性辅助检查；不等同听音验收。"""
import csv
import difflib
import hashlib
import json
import re
from pathlib import Path
from _residual import normalize
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '04 分析与处理'
SOURCE = ROOT / '02 语音稿/黄檗祖师_宛陵录_33_语音稿.md'
DRAFT = OUT / '回归测试输出/L33_AI校对稿.md'

def main():
    source, draft = SOURCE.read_text(), DRAFT.read_text()
    body = draft.split('# L33 AI 校对正文',1)[1].split('# 校注与听音待核',1)[0]
    assert draft.startswith('# L33 讲解涉及的经文原文')
    assert not re.search(r'\d+:\d+|发言人\d|<!--',body)
    clean = re.sub(r'〔[^〕]*〕','',body)
    for p in clean.strip().split('\n\n \n\n'):
        assert '\n' not in p, '段内硬换行或非标准分隔'
    terms=['销我亿劫颠倒想','不历僧祇获法身','尽恒沙劫不得','直了见性',
           '皆属不了义教中收','情存一念悟，宁越昔时迷','祖师心出虚空外',
           '祖师心且非有限量','非非有无限量','你今学者','念念不异',
           '佛身无为，不堕诸数','八斛四斗','祇见假舍利','唯炼唯精，金骨常存',
           '诸佛心同太虚','此从你妄想心生，即见舍利','知见立知，即无明本',
           '若以色见我','行亦禅，坐亦禅','无智亦无得']
    for term in terms: assert term in body, term
    pending = set(re.findall(r'〔听音待核(\d+)〕',body))
    assert pending == {f'{n:02}' for n in range(1,40)}
    notes = draft.split('# 校注与听音待核',1)[1]
    for n in pending: assert f'| {n} |' in notes
    src, target = normalize(source), normalize(clean)
    ratio = len(target)/len(src)
    assert .93 < ratio < 1.05, ratio
    # 用全局单调字符对齐给每个原始时间块提供正文定位；仍须人工语义审阅。
    parts = re.split(r'发言人\d+\s+(\d+:\d+(?::\d+)?)',source)
    chunks = [(parts[i],normalize(parts[i+1])) for i in range(1,len(parts),2)]
    joined = ''.join(text for _,text in chunks)
    matches = difflib.SequenceMatcher(None,joined,target,autojunk=False).get_matching_blocks()
    position = 0
    with (OUT/'L33_AI校对分段核验.tsv').open('w',newline='') as f:
        writer=csv.writer(f,delimiter='\t')
        writer.writerow(['时间','ASR净字数','正文净字符起点','正文净字符终点','相同字符数','核验说明'])
        for stamp,text in chunks:
            spans=[]
            for a,b,size in matches:
                lo,hi=max(a,position),min(a+size,position+len(text))
                if lo<hi:spans.append((b+lo-a,b+hi-a,hi-lo))
            assert spans, stamp
            writer.writerow([stamp,len(text),min(x[0] for x in spans),max(x[1] for x in spans),
                             sum(x[2] for x in spans),'单调字符对齐定位；已逐段文本审阅，未听音'])
            position+=len(text)
    files=[SOURCE,DRAFT,OUT/'L33_原典核对.json',OUT/'L33_原典核对.md',
           OUT/'L33_AI校对分段核验.tsv',OUT/'L33_自动规则复核.tsv',OUT/'L33处理报告_AI校对.md',
           ROOT/'处理脚本和语料/宁波口音佛教讲经_ASR词典.json']
    result={'lecture':33,'dictionary_version':'6.29','proofreader_version':'1.15',
            'source_blocks':len(chunks),'aligned_blocks':len(chunks),'asr_net_characters':len(src),
            'body_net_characters':len(target),'body_asr_ratio':ratio,'pending_audio_groups':len(pending),
            'audio_reviewed':False,'human_final':False,'training_truth':False,
            'coverage_note':'字符对齐、字数比及文本审阅不能替代音频核听或作为准确率',
            'hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    (OUT/'L33_AI校对自检.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='hashes'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()

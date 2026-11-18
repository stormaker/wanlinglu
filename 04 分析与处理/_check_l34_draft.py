#!/usr/bin/env python3
"""L34文本、原典摘录及分段完整性检查；不替代音频验收。"""
import csv
import difflib
import hashlib
import json
import re
from pathlib import Path
from _residual import normalize

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '04 分析与处理'
SOURCE = ROOT / '02 语音稿/黄檗祖师_宛陵录_34_语音稿.md'
DRAFT = OUT / '回归测试输出/L34_AI校对稿.md'
SOURCE_HASH = '386273673661815f3a6c60967135674949eb64eae4f5e3455f644afec5710e24'
DICT_HASH = 'f883949df26970168dfd5c2571829abc50c05acf641c5c92b97b401d7b624156'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    assert sha(SOURCE) == SOURCE_HASH, '输入已变更，须重审'
    dictionary = ROOT / '处理脚本和语料/宁波口音佛教讲经_ASR词典.json'
    assert sha(dictionary) == DICT_HASH, '交付所据词典已变更'
    source, draft = SOURCE.read_text(), DRAFT.read_text()
    assert draft.startswith('# L34 讲解涉及的经文原文')
    body = draft.split('# L34 AI 校对正文', 1)[1].split('# 校注与听音待核', 1)[0].strip()
    assert not re.search(r'\d+:\d+|发言人\s*\d|<!--', body), '正文有时间戳或隐藏标记'
    paragraphs = body.split('\n\n \n\n')
    assert all('\n' not in p for p in paragraphs), '段内硬换行或分隔格式错误'
    notes = draft.split('# 校注与听音待核', 1)[1]
    pending = set(re.findall(r'〔听音待核(\d+)〕', body))
    assert pending == {f'{i:02d}' for i in range(1, 30)}
    assert all(f'| {i} |' in notes for i in pending)
    assert all(f'〔校注{i}〕' in body for i in 'ABCDE')
    clean = re.sub(r'〔[^〕]*〕', '', body)
    terms = ['和尚还有舍利否', '以十指撮尽妙高峰为微尘', '夫参禅学道',
             '祇论忘机即佛道隆', '分别即魔军盛', '无毛头许少法可得',
             '祖传法付与何人', '无法与人', '觅心不可得故', '若有所得，全归生灭',
             '无明即是一切诸佛得道之处', '所见一尘一色', '便合无边理性',
             '举足下足，不离道场', '道场者，无所得也', '祇无所得，名为坐道场',
             '明暗是代谢之法', '不明祇是本明', '乱却天下人眼', '不能测佛智',
             '父亲传家产给儿子', '无人受法', '受法的人空', '患在度量']
    assert all(term in body for term in terms), [term for term in terms if term not in body]
    assert '佛心传家产' not in body and '受筏' not in body
    source_parts = re.split(r'发言人\d+\s+(\d+:\d+)', source)
    chunks = [(source_parts[i], source_parts[i + 1]) for i in range(1, len(source_parts), 2)]
    with (OUT / 'L34_AI校对分段审阅.tsv').open() as f:
        reviewed = list(csv.DictReader(f, delimiter='\t'))
    assert [row['原稿时间块'] for row in reviewed] == [t for t, _ in chunks]
    assert len(chunks) == len(reviewed) == 72
    authored = ''.join(row['校对文本'] for row in reviewed)
    assert normalize(re.sub(r'〔[^〕]*〕', '', authored)) == normalize(clean), '分段审阅内容与最终正文不一致'
    src, target = normalize(source), normalize(clean)
    ratio = len(target) / len(src)
    assert .93 <= ratio <= 1.05, ratio
    joined = ''.join(normalize(text) for _, text in chunks)
    matches = difflib.SequenceMatcher(None, joined, target, autojunk=False).get_matching_blocks()
    position = 0
    with (OUT / 'L34_AI校对分段核验.tsv').open('w', newline='') as f:
        w = csv.writer(f, delimiter='\t')
        w.writerow(['时间','ASR净字数','正文净字符起点','正文净字符终点','相同字符数','核验说明'])
        for stamp, raw in chunks:
            text = normalize(raw)
            spans = []
            for a, b, size in matches:
                lo, hi = max(a, position), min(a + size, position + len(text))
                if lo < hi:
                    spans.append((b + lo - a, b + hi - a, hi - lo))
            assert spans, stamp
            w.writerow([stamp, len(text), min(x[0] for x in spans), max(x[1] for x in spans),
                        sum(x[2] for x in spans), '已逐段文本审阅；单调字符定位，未听音'])
            position += len(text)
    provenance = json.loads((OUT / 'L34_原典核对.json').read_text())
    for item in provenance['sources']:
        assert sha(ROOT / item['local_xml']) == item['xml_sha256'], item['id']
    files = [SOURCE, DRAFT, dictionary, OUT / 'L34_原典核对.json', OUT / 'L34_原典核对.md',
             OUT / 'L34_AI校对分段审阅.tsv', OUT / 'L34_AI校对分段核验.tsv',
             OUT / 'L34_自动规则复核.tsv', OUT / 'L34处理报告_AI校对.md', Path(__file__)]
    result = {'lecture': 34, 'dictionary_version': '6.30', 'proofreader_version': '1.16',
              'source_blocks': len(chunks), 'reviewed_blocks': len(reviewed), 'aligned_blocks': len(chunks),
              'body_paragraphs': len(paragraphs), 'asr_net_characters': len(src),
              'body_net_characters': len(target), 'body_asr_ratio': ratio, 'pending_audio_groups': len(pending),
              'scripture_excerpt_groups': len(provenance['sources']), 'audio_reviewed': False,
              'human_final': False, 'training_truth': False,
              'coverage_note': '字数比、逐段文本审阅及字符定位不代表听音准确率',
              'hashes': {str(p.relative_to(ROOT)): sha(p) for p in files}}
    (OUT / 'L34_AI校对自检.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'hashes'}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()

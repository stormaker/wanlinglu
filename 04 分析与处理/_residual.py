#!/usr/bin/env python3
"""
自动校对后残差分析 — 词典自主学习辅助工具

对每讲：
  1. 读 ASR → 按词典 priority 全局替换（复用 asr_proofread 逻辑）
  2. 归一化(去时间戳/空格/标点/markdown) 自动校对版 与 精校稿
  3. SequenceMatcher 算 相似度 + 残差块
  4. 输出 残差错误对（自动校对后仍未命中的 asr→gold）

用法：
    python3 _residual.py            # L1-8 全量基线表
    python3 _residual.py 8          # 仅看第 8 讲，并导出残差候选 TSV
"""
import re, sys, json, difflib
from pathlib import Path
from collections import Counter

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
ASR_DIR = ROOT / '02 语音稿'
GOLD_DIR = ROOT / '03 精校稿'
OUT_DIR = ROOT / '04 分析与处理'
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'

PUNCT = r'[。，、；：？！“”‘’「」『』（）()【】《》〈〉—…·"\']'

def normalize(text: str) -> str:
    text = re.sub(r'^黄檗祖师.*\n.*\n', '', text)
    text = re.sub(r'发言人\s*\d+\s*\d+:\d+', '', text)
    text = re.sub(r'\d+:\d+:\d+', '', text)
    text = re.sub(r'\d+:\d+', '', text)
    text = re.sub(r'\*{1,3}', '', text)
    text = re.sub(r'#{1,6}\s', '', text)
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'[_`~>|\\]', '', text)
    text = re.sub(r'\s+', '', text)
    text = re.sub(PUNCT, '', text)
    return text

def apply_rules(text, rules):
    sorted_rules = sorted(
        rules,
        key=lambda r: (
            -r['priority'],
            -int(r.get('context_anchored', False)),
            -len(r['from']) if r.get('context_anchored', False) else 0,
        ),
    )
    n = 0
    protected_outputs = []
    for rule in sorted_rules:
        if rule.get('_'):
            continue
        if rule['from'] == rule['to']:
            continue
        c = text.count(rule['from'])
        if c > 0:
            if rule.get('context_anchored'):
                marker = chr(0xF0000 + len(protected_outputs))
                if marker in text:
                    raise ValueError('上下文规则保护占位符与输入文本冲突')
                text = text.replace(rule['from'], marker)
                protected_outputs.append((marker, rule['to']))
            else:
                text = text.replace(rule['from'], rule['to'])
            n += c
    for marker, target in protected_outputs:
        text = text.replace(marker, target)
    return text, n

def load_pair(n):
    ap = ASR_DIR / f'黄檗祖师_宛陵录_{n}_语音稿.txt'
    if not ap.exists():
        ap = ASR_DIR / f'黄檗祖师_宛陵录_{n}_语音稿.md'
    asr = ap.read_text(encoding='utf-8')
    gp = GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.txt'
    if not gp.exists():
        gp = GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.md'
    gold = gp.read_text(encoding='utf-8')
    return asr, gold

def residual_pairs(asr_raw, gold_raw, rules, max_len=20):
    """自动校对后 → 与精校稿对齐 → 残差块"""
    auto_raw, nsub = apply_rules(asr_raw, rules)
    auto = normalize(auto_raw)
    gold = normalize(gold_raw)
    sm = difflib.SequenceMatcher(None, auto, gold)
    ratio = sm.ratio()
    pairs = []
    residual_blocks = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        a = auto[i1:i2]; g = gold[j1:j2]
        if not a and not g:
            continue
        if len(a) > max_len and len(g) > max_len:
            continue  # 讲者展开口语，非 ASR 错
        residual_blocks += 1
        ctx = auto[max(0,i1-6):min(len(auto),i2+6)]
        pairs.append((a, g, ctx))
    return ratio, residual_blocks, nsub, pairs, len(auto), len(gold)

def is_hc(a, g):
    if not a or not g: return False
    if len(a) < 2 and len(g) < 2: return False
    if not re.search(r'[一-龥]', a) or not re.search(r'[一-龥]', g): return False
    ratio = max(len(a),len(g))/max(1,min(len(a),len(g)))
    if ratio > 4: return False
    return True

def main():
    d = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    rules = d['rules']
    ver = d['meta']['version']
    print(f"词典 v{ver}（{len(rules)} 条）\n")
    print(f"{'讲':>3} | {'相似度':>8} | {'残差块':>6} | {'替换次':>6} | auto字 / gold字")
    print('-'*60)
    target = int(sys.argv[1]) if len(sys.argv) > 1 else None
    detail_pairs = None
    # 动态探测已有精校稿（L1..N），无需每讲改 range
    available = []
    for n in range(1, 100):
        if (GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.txt').exists() or \
           (GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.md').exists():
            available.append(n)
    for n in available:
        asr, gold = load_pair(n)
        ratio, rb, nsub, pairs, la, lg = residual_pairs(asr, gold, rules)
        flag = ' ←' if target == n else ''
        print(f"{n:>3} | {ratio*100:>7.2f}% | {rb:>6} | {nsub:>6} | {la} / {lg}{flag}")
        if target == n:
            detail_pairs = pairs

    if target and detail_pairs is not None:
        hc = [(a,g,c) for a,g,c in detail_pairs if is_hc(a,g)]
        uniq = Counter((a,g) for a,g,_ in hc)
        ctxmap = {}
        for a,g,c in hc:
            ctxmap.setdefault((a,g), c)
        out = OUT_DIR / f'L{target}_残差候选.tsv'
        with out.open('w', encoding='utf-8') as f:
            f.write("count\tauto(残)\tgold(正)\tcontext\n")
            for (a,g),cnt in uniq.most_common():
                f.write(f"{cnt}\t{a}\t{g}\t{ctxmap[(a,g)]}\n")
        print(f"\n第 {target} 讲残差块 {len(detail_pairs)} 个，高置信 {len(hc)}，去重 {len(uniq)}")
        print(f"✓ 残差候选已导出：{out}")

if __name__ == '__main__':
    main()

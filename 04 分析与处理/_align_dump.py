#!/usr/bin/env python3
"""
生 ASR ↔ 精校稿 句级整列差分 dumper（规则 curation 辅助）

与 _residual.py 不同：本工具对 *原始 ASR*（不经词典替换）与精校稿做对齐，
把字符级 diff 合并成「句级块」，输出 (asr子串, gold子串, 前后文)。
asr 子串直接从原始 ASR 抽取（保证 _upgrade recover 一定能命中）。

用法：python3 _align_dump.py 10   # 导出 L10_整列差分.tsv
"""
import argparse
import difflib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASR_DIR = ROOT / '02 语音稿'
GOLD_DIR = ROOT / '03 精校稿'
OUT_DIR = ROOT / '04 分析与处理'

PUNCT = r'[。，、；：？！“”‘’「」『』（）()【】《》〈〉—…·"\'\.]'
TIMED_PREFIX = re.compile(r'^\[\d{2}:\d{2}:\d{2}\.\d{3} --> \d{2}:\d{2}:\d{2}\.\d{3}\][ \t]*', re.M)


def resolve_asr_path(directory, lecture):
    stem = f'黄檗祖师_宛陵录_{lecture}_语音稿'
    candidates = [directory / f'{stem}{suffix}' for suffix in ('.txt', '.md', '_时间轴.txt')]
    return next((path for path in candidates if path.is_file()), candidates[0])


def clean_with_map(text):
    """去时间戳/说话人/markdown/空格/标点/数字，返回 (clean串, clean_idx->orig_idx 映射)"""
    # 先做整体替换（位置无关的删除用占位保持映射困难）——改为逐字过滤
    # 预处理：删时间戳行标记，但保留字符位置较难；这里直接逐字判断
    drop = set()
    # 标记需删除的区段（时间戳/说话人）
    for m in re.finditer(r'发言人\s*\d+\s*\d+:\d+', text):
        drop.update(range(m.start(), m.end()))
    for m in TIMED_PREFIX.finditer(text):
        drop.update(range(m.start(), m.end()))
    for m in re.finditer(r'\d+:\d+:\d+|\d+:\d+', text):
        drop.update(range(m.start(), m.end()))
    for m in re.finditer(r'\[([^\]]*)\]\([^)]*\)', text):
        # 链接：保留 label，删其它——简化：整体删
        drop.update(range(m.start(), m.end()))
    punct_re = re.compile(PUNCT)
    md_re = re.compile(r'[\*#_`~>|\\0-9]')
    clean = []; cmap = []; breaks = set()
    prev_dropped_ts = False
    for i, ch in enumerate(text):
        if i in drop:
            prev_dropped_ts = True
            continue
        if ch.isspace():
            continue
        if punct_re.match(ch) or md_re.match(ch):
            continue
        if prev_dropped_ts:
            breaks.add(len(clean))   # 此 clean 位置之前刚删过时间戳 → 硬断点
            prev_dropped_ts = False
        clean.append(ch); cmap.append(i)
    return ''.join(clean), cmap, breaks

def restore(text, cmap, i1, i2):
    """clean[i1:i2] -> 原始带标点子串"""
    if i1 >= i2:
        return ''
    s = cmap[i1]; e = cmap[i2-1] + 1
    return text[s:e]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lecture', type=int)
    parser.add_argument('gap', type=int, nargs='?', default=8)
    parser.add_argument('anchor', type=int, nargs='?', default=4)
    parser.add_argument('--asr', type=Path)
    parser.add_argument('--gold', type=Path)
    args = parser.parse_args()
    n = args.lecture
    asr = (args.asr or resolve_asr_path(ASR_DIR, n)).read_text(encoding='utf-8')
    gp = GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.md'
    if not gp.exists():
        gp = GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.txt'
    gold = (args.gold or gp).read_text(encoding='utf-8')

    a_clean, a_map, a_breaks = clean_with_map(asr)
    g_clean, g_map, _ = clean_with_map(gold)

    sm = difflib.SequenceMatcher(None, a_clean, g_clean, autojunk=False)
    ops = sm.get_opcodes()

    # 合并到「节级」：从一个非 equal 起，向后吞掉所有 equal_run <= GAP 的 equal
    # 段（以及其后的非 equal），直到遇到一个 equal_run > GAP 才收口。
    GAP = args.gap
    blocks = []  # (ai1, ai2, gi1, gi2)
    i = 0
    while i < len(ops):
        tag, i1, i2, j1, j2 = ops[i]
        if tag == 'equal':
            i += 1; continue
        ai1, gi1 = i1, j1
        ai2, gi2 = i2, j2
        k = i + 1
        while k < len(ops):
            t2, x1, x2, y1, y2 = ops[k]
            if t2 == 'equal':
                if (x2 - x1) <= GAP and k + 1 < len(ops):
                    # 小 equal：吞掉它，继续看后面的非 equal
                    k += 1
                    continue
                else:
                    break
            else:
                ai2, gi2 = x2, y2
                k += 1
        blocks.append((ai1, ai2, gi1, gi2))
        i = k

    # 在硬断点（时间戳位置）处切分跨段块，避免 from_raw 混入时间戳
    sbreaks = sorted(a_breaks)
    def split_block(ai1, ai2, gi1, gi2):
        inner = [b for b in sbreaks if ai1 < b < ai2]
        if not inner:
            return [(ai1, ai2, gi1, gi2)]
        # 用局部 matcher 把 ASR 断点映射到 gold 坐标
        loc = difflib.SequenceMatcher(None, a_clean[ai1:ai2], g_clean[gi1:gi2], autojunk=False)
        def map_a_to_g(apos):
            rel = apos - ai1
            best = gi2 - gi1
            for tag, x1, x2, y1, y2 in loc.get_opcodes():
                if x1 <= rel <= x2:
                    if tag == 'equal':
                        return gi1 + y1 + (rel - x1)
                    return gi1 + y1
            return gi1 + best
        cuts_a = [ai1] + inner + [ai2]
        cuts_g = [gi1] + [map_a_to_g(b) for b in inner] + [gi2]
        out = []
        for s in range(len(cuts_a) - 1):
            out.append((cuts_a[s], cuts_a[s+1], cuts_g[s], cuts_g[s+1]))
        return out
    blocks = [sb for b in blocks for sb in split_block(*b)]

    # 锚定：两侧各取 K 个「等价」上下文字符，使 1-字置换也成为安全规则
    K = args.anchor
    def anchor_len(side, ai, gi):
        """side='L': 返回 ai/gi 左侧最长等价前缀长度(<=K)；遇硬断点即止"""
        k = 0
        while k < K:
            if side == 'L':
                if ai-1-k < 0 or gi-1-k < 0: break
                if (ai-k) in a_breaks: break   # 左扩到断点：不跨时间戳
                if a_clean[ai-1-k] != g_clean[gi-1-k]: break
            else:
                if ai+k >= len(a_clean) or gi+k >= len(g_clean): break
                if (ai+k) in a_breaks: break   # 右扩到断点
                if a_clean[ai+k] != g_clean[gi+k]: break
            k += 1
        return k

    out = OUT_DIR / f'L{n}_整列差分.tsv'
    rows = []
    for ai1, ai2, gi1, gi2 in blocks:
        a_clean_sub = a_clean[ai1:ai2]
        g_clean_sub = g_clean[gi1:gi2]
        if a_clean_sub == g_clean_sub:
            continue
        la, lg = len(a_clean_sub), len(g_clean_sub)
        kl = anchor_len('L', ai1, gi1)
        kr = anchor_len('R', ai2, gi2)
        af = a_clean[ai1-kl:ai2+kr]
        # from_raw：从 ASR 还原带标点的真实子串（asr_proofread literal 命中）
        from_raw = restore(asr, a_map, ai1-kl, ai2+kr).replace('\n', '')
        # to_punct：从 gold 还原带标点/引号的真实子串（去 markdown 残留）
        to_punct = restore(gold, g_map, gi1-kl, gi2+kr)
        to_punct = re.sub(r'[\*#>`~|\\]', '', to_punct).replace('\n', '').strip()
        ctx = a_clean[max(0,ai1-6):min(len(a_clean), ai2+6)]
        rows.append((la, lg, af, from_raw, to_punct, ctx))

    with out.open('w', encoding='utf-8') as f:
        f.write("len_a\tlen_g\tanchored_from_clean\tfrom_raw\tto_punct\tctx\n")
        for r in rows:
            f.write('\t'.join(str(x) for x in r) + '\n')
    print(f"L{n}: {len(rows)} 个句级差分块 → {out}")
    print(f"  asr_clean 总字 {len(a_clean)} / gold_clean 总字 {len(g_clean)}")

if __name__ == '__main__':
    main()

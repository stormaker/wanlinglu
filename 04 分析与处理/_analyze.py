#!/usr/bin/env python3
"""
ASR ↔ 精校稿 差异分析 + n-gram 回归分析
基于黄檗《宛陵录》全量语料（L1-6）

输出：
- 底本章节定位.md
- ASR错误对照_第N讲.md
- ASR错误对照_合并版.md
- ngram回归分析.md
- 错误对(asr→正确).tsv  机读 (供词典生成)
"""
import re
import os
import json
import difflib
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
ASR_DIR = ROOT / '02 语音稿'
GOLD_DIR = ROOT / '03 精校稿'
OUT_DIR = ROOT / '04 分析与处理'
DICT_DIR = ROOT / '处理脚本和语料'
BENCH_FILE = ROOT / '01 底本' / '黄檗断际禅师宛陵录_底本_古籍版.txt'

# 可用讲次：自动检测 02 语音稿/ 下的文件
AVAILABLE_LECTURES = sorted(
    int(p.stem.split('_')[2])
    for p in ASR_DIR.glob('黄檗祖师_宛陵录_*_语音稿.txt')
    if p.stem.split('_')[2].isdigit()
)

# ============================================================
# Step 1: 读 + 清洗
# ============================================================
def normalize(text: str) -> str:
    """归一化：移除发言人时间戳/换行/空格/标题元数据/Markdown 标记"""
    # 去掉文件首部元数据（前 2-3 行）
    text = re.sub(r'^黄檗祖师.*\n.*\n', '', text)
    # 去掉 "发言人 HH:MM" 时间戳行
    text = re.sub(r'发言人\s*\d+\s*\d+:\d+', '', text)
    text = re.sub(r'\d+:\d+:\d+', '', text)
    text = re.sub(r'\d+:\d+', '', text)
    # 去掉 Markdown 标记（**bold** / *italic* / # 标题 / [link](...) 等）
    text = re.sub(r'\*{1,3}', '', text)
    text = re.sub(r'#{1,6}\s', '', text)
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'[_`~>|\\]', '', text)
    # 去掉换行 + 空格
    text = re.sub(r'\s+', '', text)
    # 去标点（仅用于 diff，不影响最终输出）
    return text


def load_pair(n: int):
    """加载第 n 讲 ASR 与精校稿；精校稿支持 .txt 和 .md 两种扩展名"""
    asr_path = ASR_DIR / f'黄檗祖师_宛陵录_{n}_语音稿.txt'
    # 精校稿：优先 .txt，再 .md
    gold_path = GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.txt'
    if not gold_path.exists():
        gold_path = GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.md'
    asr = asr_path.read_text(encoding='utf-8')
    gold = gold_path.read_text(encoding='utf-8')
    return asr, gold


# ============================================================
# Step 2: 滑窗对齐 — 用 SequenceMatcher 找差异块
# ============================================================
def extract_error_pairs(asr_raw: str, gold_raw: str, min_len: int = 2, max_len: int = 20):
    """
    返回 List[(asr_chunk, gold_chunk, asr_context)]
    使用 difflib.SequenceMatcher 找出所有差异块
    """
    asr = normalize(asr_raw)
    gold = normalize(gold_raw)

    # 移除标点用于对齐（仅差异检测层）
    asr_clean = re.sub(r'[。，、；：？！""''「」『』（）()【】《》〈〉—…·"]', '', asr)
    gold_clean = re.sub(r'[。，、；：？！""''「」『』（）()【】《》〈〉—…·"]', '', gold)

    sm = difflib.SequenceMatcher(None, asr_clean, gold_clean)
    pairs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        asr_chunk = asr_clean[i1:i2]
        gold_chunk = gold_clean[j1:j2]
        # 跳过纯空 / 超长块（超长块通常是讲者展开口语，非 ASR 错）
        if not asr_chunk and not gold_chunk:
            continue
        if len(asr_chunk) > max_len and len(gold_chunk) > max_len:
            # 大块差异：这是讲者自由展开，非 ASR 错——只取边界上下文
            continue
        # 提取 ASR 上下文（前后各 8 字）
        ctx_a = asr_clean[max(0, i1-8):min(len(asr_clean), i2+8)]
        pairs.append((asr_chunk, gold_chunk, ctx_a))
    return pairs, asr_clean, gold_clean


# ============================================================
# Step 3: 底本章节定位
# ============================================================
def load_bench_sections():
    """读底本，返回 [(标题, 内容, 关键句首)]"""
    text = BENCH_FILE.read_text(encoding='utf-8')
    # 按【...】分段
    sections = []
    cur_title = None
    cur_body = []
    for line in text.splitlines():
        m = re.match(r'^【(.+?)】$', line.strip())
        if m:
            if cur_title:
                sections.append((cur_title, ''.join(cur_body).strip()))
            cur_title = m.group(1)
            cur_body = []
        elif cur_title:
            cur_body.append(line)
    if cur_title:
        sections.append((cur_title, ''.join(cur_body).strip()))
    return sections


def locate_in_bench(gold_text: str, sections):
    """
    给定精校稿，找到它引用了底本的哪些段落
    策略：用底本每段的"开头 6-12 字"在精校稿里 grep
    """
    gold_clean = re.sub(r'[\s。，、；：？！""''「」『』（）()【】《》〈〉—…·""""]', '', gold_text)
    hits = []
    for title, body in sections:
        body_clean = re.sub(r'[\s。，、；：？！]', '', body)
        if not body_clean:
            continue
        # 取每段开头 12 字作为指纹
        fingerprint = body_clean[:12]
        if not fingerprint:
            continue
        if fingerprint in gold_clean:
            pos = gold_clean.index(fingerprint)
            hits.append((title, fingerprint, pos, body_clean[:60]))
        else:
            # 退化：尝试 8 字
            fp8 = body_clean[:8]
            if fp8 in gold_clean and len(fp8) >= 6:
                pos = gold_clean.index(fp8)
                hits.append((title, fp8, pos, body_clean[:60]))
    hits.sort(key=lambda x: x[2])
    return hits


# ============================================================
# Step 4: n-gram 回归
# ============================================================
def ngram_analysis(all_pairs):
    """
    返回：
    - char_bigram: 哪些 2-gram 在 ASR 端最常错
    - sound_pattern: 按拼音相似性聚类的错误规律
    """
    asr_2gram = Counter()
    asr_3gram = Counter()
    gold_2gram = Counter()
    gold_3gram = Counter()

    # 对齐错误对：count by length pattern
    len_pattern = Counter()

    # 错误词长度分布
    asr_lens = Counter()
    for a, g, _ in all_pairs:
        if 1 <= len(a) <= 10 and 1 <= len(g) <= 10:
            asr_lens[(len(a), len(g))] += 1
        # 提取 ASR 端的 2-gram 和 3-gram
        for i in range(len(a) - 1):
            asr_2gram[a[i:i+2]] += 1
        for i in range(len(a) - 2):
            asr_3gram[a[i:i+3]] += 1
        for i in range(len(g) - 1):
            gold_2gram[g[i:i+2]] += 1
        for i in range(len(g) - 2):
            gold_3gram[g[i:i+3]] += 1
        len_pattern[(len(a), len(g))] += 1

    return {
        'asr_2gram': asr_2gram,
        'asr_3gram': asr_3gram,
        'gold_2gram': gold_2gram,
        'gold_3gram': gold_3gram,
        'len_pattern': len_pattern,
    }


# ============================================================
# Step 5: 高置信度错误对提取（去掉短/噪音对）
# ============================================================
def is_high_confidence_pair(a: str, g: str) -> bool:
    """判断是否高置信错误对，可直接进词典"""
    # 长度比 0.5-2.0
    if not a or not g:
        return False
    if len(a) < 2 and len(g) < 2:
        return False
    # 长度比例
    ratio = max(len(a), len(g)) / min(len(a), len(g))
    if ratio > 3:
        return False
    # 必须有汉字
    if not re.search(r'[一-龥]', a):
        return False
    if not re.search(r'[一-龥]', g):
        return False
    return True


# ============================================================
# 主流程
# ============================================================
def main():
    print("="*70)
    print("ASR ↔ 精校稿 全量差异分析")
    print("="*70)

    sections = load_bench_sections()
    print(f"\n底本段落数：{len(sections)}")

    all_pairs = []
    by_lecture = {}
    lecture_bench_hits = {}

    print(f"  检测到讲次：{AVAILABLE_LECTURES}")

    for n in AVAILABLE_LECTURES:
        # 跳过没有精校稿的讲次
        gold_txt = GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.txt'
        gold_md  = GOLD_DIR / f'黄檗祖师_宛陵录_{n}_精校稿.md'
        if not gold_txt.exists() and not gold_md.exists():
            print(f"\n--- 第 {n} 讲：精校稿未找到，跳过 ---")
            continue
        print(f"\n--- 第 {n} 讲 ---")
        asr_raw, gold_raw = load_pair(n)
        pairs, asr_clean, gold_clean = extract_error_pairs(asr_raw, gold_raw)
        by_lecture[n] = {
            'pairs': pairs,
            'asr_clean': asr_clean,
            'gold_clean': gold_clean,
            'asr_raw': asr_raw,
            'gold_raw': gold_raw,
        }
        all_pairs.extend(pairs)

        # 底本定位
        hits = locate_in_bench(gold_clean, sections)
        lecture_bench_hits[n] = hits
        print(f"  语音稿 {len(asr_clean)} 字 / 精校稿 {len(gold_clean)} 字 / 差异块 {len(pairs)} 个")
        print(f"  底本命中：{len(hits)} 段")
        for title, _, _, _ in hits:
            print(f"    · {title}")

    # 高置信对
    hc_pairs = [(a, g, ctx) for a, g, ctx in all_pairs if is_high_confidence_pair(a, g)]
    print(f"\n全量差异块：{len(all_pairs)}")
    print(f"高置信错误对（可入词典）：{len(hc_pairs)}")

    # 去重统计
    hc_uniq = Counter()
    for a, g, _ in hc_pairs:
        hc_uniq[(a, g)] += 1
    print(f"去重后唯一错误对：{len(hc_uniq)}")

    # n-gram
    nga = ngram_analysis(all_pairs)

    # 保存所有结果到全局变量供后续 write_* 调用
    return {
        'sections': sections,
        'by_lecture': by_lecture,
        'lecture_bench_hits': lecture_bench_hits,
        'all_pairs': all_pairs,
        'hc_pairs': hc_pairs,
        'hc_uniq': hc_uniq,
        'ngram': nga,
    }


if __name__ == '__main__':
    result = main()

    # 落盘高置信对 TSV
    tsv_path = OUT_DIR / '错误对_去重.tsv'
    with tsv_path.open('w', encoding='utf-8') as f:
        f.write("count\tasr\tgold\n")
        for (a, g), c in result['hc_uniq'].most_common():
            f.write(f"{c}\t{a}\t{g}\n")
    print(f"\n✓ 错误对 TSV 已保存：{tsv_path}")

    # 落盘 JSON 中间产物（供后续工具消费）
    intermediate = OUT_DIR / '_intermediate.json'
    out = {
        'all_pairs_count': len(result['all_pairs']),
        'hc_pairs_count': len(result['hc_pairs']),
        'hc_uniq': [
            {'asr': a, 'gold': g, 'count': c}
            for (a, g), c in result['hc_uniq'].most_common()
        ],
        'lecture_bench_hits': {
            n: [{'title': t, 'fingerprint': f, 'pos': p, 'preview': pv}
                for t, f, p, pv in hits]
            for n, hits in result['lecture_bench_hits'].items()
        },
        'ngram_top_asr_2gram': result['ngram']['asr_2gram'].most_common(50),
        'ngram_top_asr_3gram': result['ngram']['asr_3gram'].most_common(30),
        'len_pattern': sorted(
            result['ngram']['len_pattern'].items(),
            key=lambda x: -x[1]
        )[:20],
    }
    intermediate.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"✓ 中间产物已保存：{intermediate}")

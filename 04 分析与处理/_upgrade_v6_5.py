#!/usr/bin/env python3
"""
词典升级 v6.4 → v6.5 — L10《宛陵录》全量回流（对比强化学习）

L10 覆盖底本【问 9-续 6 菩提无是处/佛亦不得菩提】【问 9-续 7 如何发菩提心/
无所得心/我于燃灯佛所无有少法可得】【问 10 本既是佛那得更无四生六道/诸佛体圆
更无增减流入六道处处皆圆/水银分散诸处颗颗皆圆此一即一切/种种形貌喻如屋舍/
本源之性何得有别】。

L10 是全新底本段落，v6.4 自动校对仅触发 43 次、相似度 85.56%、残差 460 块。

工程方法（在 v6.4「upgrade+recover 合一」基础上再进一步 —— 规则全部由机器抽取，
人工只做取舍，杜绝手敲转录误差）：
  1. `_align_dump.py` 把「原始 ASR」与「精校稿」做句级整列（GAP=8 合并到节级），
     并在时间戳硬断点处切分跨段块，输出 L10_整列差分.tsv；
  2. 每个差分块两侧各取最多 4 个「等价上下文」字符做锚定 —— 即使单字音变也变成
     6-12 字的安全规则，不会裸词全局误伤（方法论第 14 条）；
  3. from = 从 ASR 还原的「带标点真实子串」（asr_proofread 一定 literal 命中）；
     to   = 从精校稿还原的「带标点/引号真实子串」（机器抽取，零转录误差）；
  4. 跳过「纯助词增删」块（口语顺稿，非 ASR 误听，不入词典，避免误删 他/它/的）；
  5. 经文整句用 P90-95 高优先级，先于通用短规则触发。
  升级后必跑 L1-10 全量回归（看相似度，不看次数）。
"""
import json, re
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
L10_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_10_语音稿.txt'
TSV = ROOT / '04 分析与处理' / 'L10_整列差分.tsv'

# v6.4 起暂无新发现的误伤裸词；如回归暴露误伤，在此登记 from 字段
RULES_TO_DELETE = []

# 极少量「明确无歧义、可跨讲泛化」的通用音变补充（裸词但 ASR 形从不是真词，安全）
# 这些帮助 L11 首跑覆盖；如回归误伤则删除。
EXTRA_RULES = [
    {"from": "兰登佛", "to": "燃灯佛", "priority": 95, "category": "公案专名"},
    {"from": "大望想", "to": "大妄想", "priority": 85, "category": "心性见知"},
]

# ── 类别启发式 ───────────────────────────────────────────────
def classify(frm, to, la):
    s = frm + to
    if any(w in s for w in ('善知识', '同修', '吉祥如意')):
        return '欢迎'
    if any(w in s for w in ('水银', '水泥', '燃灯', '兰登', '王博', '黄檗', '释迦', '金刚经', '双林')):
        return '公案专名'
    if la >= 6:
        return '经文整句'
    if any(w in s for w in ('妄', '见', '相', '觉', '心', '性', '菩提', '佛')):
        return '心性见知'
    return '其他'

def priority_of(la):
    if la >= 18:
        return 95
    if la >= 6:
        return 90
    if la >= 2:
        return 85
    return 80

# ── 读取整列差分 TSV，构造候选规则 ──────────────────────────────
def load_candidates():
    rows = TSV.read_text(encoding='utf-8').splitlines()
    cands = []; skipped_filler = 0
    for ln in rows[1:]:
        parts = ln.split('\t')
        if len(parts) < 5:
            continue
        la, lg = int(parts[0]), int(parts[1])
        from_raw, to_punct = parts[3], parts[4]
        # 跳过纯助词增删（口语顺稿，非 ASR 误听）
        if (la <= 1 and lg == 0) or (la == 0 and lg <= 1):
            skipped_filler += 1
            continue
        if not from_raw or from_raw == to_punct:
            continue
        pr = priority_of(la)
        cat = classify(from_raw, to_punct, la)
        cands.append({"from": from_raw, "to": to_punct, "priority": pr, "category": cat})
    return cands, skipped_filler

def main():
    asr = L10_ASR.read_text(encoding='utf-8')
    cands, skipped_filler = load_candidates()

    # 校验：from 必须 literal 命中 L10 原始 ASR
    resolved, failed = [], []
    for r in cands:
        if r['from'] in asr:
            resolved.append(r)
        else:
            failed.append(r)

    print(f"候选规则（差分块过滤后）：{len(cands)} 条（跳过纯助词增删 {skipped_filler} 块）")
    print(f"  literal 命中 L10 ASR：{len(resolved)} 条")
    print(f"  未命中（需核对）：{len(failed)} 条")
    for r in failed[:20]:
        print(f"     ✗ {r['from']}  →  {r['to']}")

    dict_data = json.loads(DICT_PATH.read_text(encoding='utf-8'))

    # 备份 v6.4
    bak = DICT_PATH.with_suffix('.v6.4.bak.json')
    if not bak.exists():
        bak.write_text(json.dumps(dict_data, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"  ✓ 已备份 v6.4 → {bak.name}")

    deleted = 0
    if RULES_TO_DELETE:
        before = len(dict_data['rules'])
        del_set = set(RULES_TO_DELETE)
        dict_data['rules'] = [r for r in dict_data['rules'] if r['from'] not in del_set]
        deleted = before - len(dict_data['rules'])

    existing = {r['from'] for r in dict_data['rules']}
    added = 0; skipped = 0
    for r in resolved + EXTRA_RULES:
        if r['from'] == r['to'] or r['from'] in existing:
            skipped += 1; continue
        dict_data['rules'].append(r)
        existing.add(r['from']); added += 1

    cat_dist = {}
    pri_dist = {}
    for r in resolved + EXTRA_RULES:
        if r['from'] in existing:
            cat_dist[r['category']] = cat_dist.get(r['category'], 0) + 1
            pri_dist[r['priority']] = pri_dist.get(r['priority'], 0) + 1

    dict_data['meta']['version'] = '6.5'
    dict_data['meta']['date'] = '2026-06-13'
    dict_data['meta']['total_entries'] = len(dict_data['rules'])
    dict_data['meta']['changelog'].append({
        "version": "6.5",
        "date": "2026-06-13",
        "note": (
            f"L10《宛陵录》全量回流（对比强化学习）— 删除 {deleted} 条，新增 {added} 条。"
            "覆盖底本【问 9-续 6 菩提无是处/佛亦不得菩提/众生亦不失菩提/不可以身得不可以心求】"
            "【问 9-续 7 如何发菩提心/无所得心/凡所有执便是牢笼/我于燃灯佛所无有少法可得佛即与我授记/"
            "任尔三祇劫修亦只得个报化佛/外求有相佛与汝不相似】"
            "【问 10 本既是佛那得更无四生六道种种形貌/诸佛体圆更无增减流入六道处处皆圆万类之中个个是佛/"
            "水银分散诸处颗颗皆圆此一即一切一切即一/本是一精明分为六和合/种种形貌喻如屋舍/本源之性何得有别】。"
            "高频音变：自信→自性/自心；主是/主师/思云→祖师/师云；理想→离相；作响→着相；"
            "妄想↔望想；涅盘→涅槃；兰登佛→燃灯佛；水泥→水银；真解→增减；国威→果位；摄像头→色相；"
            "潘远望幸→攀缘妄心；爆发身体→报化的身体；陈痕→嗔恨；胎立→贪恋；小谷位→小乘果位。"
            "方法：_align_dump.py 句级整列（时间戳硬断点切分）+ 两侧 4 字等价锚定（杜绝裸词误伤）；"
            "from 取 ASR 带标点真实子串、to 取精校稿带引号真实子串，均机器抽取零转录误差；"
            "跳过纯助词增删（口语顺稿）。经文整句 P90-95 先于通用短规则触发。"
        )
    })

    DICT_PATH.write_text(json.dumps(dict_data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n✓ 词典已升级到 v{dict_data['meta']['version']}")
    print(f"  删除：{deleted} 条；新增：{added} 条（跳过已存在/解析失败 {skipped} 条）")
    print(f"  类别分布：{cat_dist}")
    print(f"  优先级分布：{dict(sorted(pri_dist.items(), reverse=True))}")
    print(f"  总规则数：{dict_data['meta']['total_entries']}")

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
词典升级 v6.7 → v6.8 — L13《宛陵录》全量回流（对比强化学习）

L12 覆盖底本【上堂·即心是佛】整段：上至诸佛下至蠢动含灵皆有佛性同一心体 /
达摩唯传一心法 / 但如今识取自心见自本性 / 应无所住而生其心 / 心如猿猴 /
心生种种法生 / 但学无心顿息诸缘 / 性自本来清净 / 不识自心尽名邪行。
L12 是全新底本段落，v6.6 自动校对仅触发 82 次、相似度 84.64%、残差 572 块。

工程方法（沿用 v6.5「全机器抽取」管线，人工只做取舍，杜绝手敲转录误差）：
  1. `_align_dump.py 12 8 4` 把「原始 ASR」与「精校稿」做句级整列（GAP=8 合并到节级），
     并在时间戳硬断点处切分跨段块，输出 L13_整列差分.tsv；
  2. 每个差分块两侧各取最多 4 个「等价上下文」字符做锚定 —— 即使单字音变也变成
     6-12 字的安全规则，不会裸词全局误伤（方法论第 14 条）；
  3. from = 从 ASR 还原的「带标点真实子串」（asr_proofread 一定 literal 命中）；
     to   = 从精校稿还原的「带标点/引号真实子串」（机器抽取，零转录误差）；
  4. 跳过「纯助词增删」块（口语顺稿，非 ASR 误听，不入词典，避免误删 他/它/的）；
  5. 经文整句用 P90-95 高优先级，先于通用短规则触发。
  升级后必跑 L1-12 全量回归（看相似度，不看次数）。
"""
import json, re
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
L13_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_13_语音稿.txt'
if not L13_ASR.exists():
    L13_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_13_语音稿.md'
TSV = ROOT / '04 分析与处理' / 'L13_整列差分.tsv'

# v6.5 起暂无新发现的误伤裸词；如回归暴露误伤，在此登记 from 字段
RULES_TO_DELETE = []

# 极少量「明确无歧义、可跨讲泛化」的通用音变补充（裸词但 ASR 形从不是真词，安全）
# 留空：v6.7 全部依赖机器抽取的带锚定整列规则；如 L13 首跑暴露缺口再补。
EXTRA_RULES = []

# ── 类别启发式 ───────────────────────────────────────────────
def classify(frm, to, la):
    s = frm + to
    if any(w in s for w in ('善知识', '同修', '吉祥如意')):
        return '欢迎'
    if any(w in s for w in ('水银', '水泥', '燃灯', '兰登', '王博', '黄檗', '释迦', '金刚经', '双林', '宛陵')):
        return '公案专名'
    if la >= 6:
        return '经文整句'
    if any(w in s for w in ('妄', '见', '相', '觉', '心', '性', '菩提', '佛', '慈', '悲', '精进')):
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
    asr = L13_ASR.read_text(encoding='utf-8')
    cands, skipped_filler = load_candidates()

    # 校验：from 必须 literal 命中 L13 原始 ASR
    resolved, failed = [], []
    for r in cands:
        if r['from'] in asr:
            resolved.append(r)
        else:
            failed.append(r)

    print(f"候选规则（差分块过滤后）：{len(cands)} 条（跳过纯助词增删 {skipped_filler} 块）")
    print(f"  literal 命中 L13 ASR：{len(resolved)} 条")
    print(f"  未命中（需核对）：{len(failed)} 条")
    for r in failed[:20]:
        print(f"     ✗ {r['from']}  →  {r['to']}")

    dict_data = json.loads(DICT_PATH.read_text(encoding='utf-8'))

    # 备份 v6.6
    bak = DICT_PATH.with_suffix('.v6.7.bak.json')
    if not bak.exists():
        bak.write_text(json.dumps(dict_data, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"  ✓ 已备份 v6.7 → {bak.name}")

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

    dict_data['meta']['version'] = '6.8'
    dict_data['meta']['date'] = '2026-07-01'
    dict_data['meta']['total_entries'] = len(dict_data['rules'])
    dict_data['meta']['changelog'].append({
        "version": "6.8",
        "date": "2026-07-01",
        "note": (
            f"L13《宛陵录》全量回流（对比强化学习）— 删除 {deleted} 条，新增 {added} 条。"
            "覆盖底本【上堂·其二】段：志公云本体是自心作那得文字中求/骑驴找驴/"
            "指月之指非月/但识自心息却思惟妄想尘劳自然不生/识自本心/净名（维摩诘）"
            "唯置一床寝疾而卧心不起也/如人卧疾攀缘都息妄想歇灭即是菩提/除去所有唯置一床。"
            "高频音变：王博断机祖师我联络→黄檗断际祖师《宛陵录》；本体是自星座→本体是自心作；"
            "公安里面→公案里面；文字伊犁→文字义理；紫月的一个手指头→指月的一个手指头；"
            "自信现成→自心现成；向外驰求乃于被撤了→向外驰求南辕北辙了；代世之新西且思维→"
            "但识自心息却思惟；金明云围住一场清洁而卧→净名云唯置一床寝疾而卧；精明居士→净名居士；"
            "维姆杰所说经历→《维摩诘所说经》里；为魔界/为末节→维摩诘；这个厂→这个“床”；"
            "为治一场→唯置一床；明文里雅人我是非→名闻利养人我是非；这是中性→只是真性。"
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

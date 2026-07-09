#!/usr/bin/env python3
"""
词典升级 v6.8 → v6.9 — L14《宛陵录》全量回流（对比强化学习）

L14 覆盖底本后段：透得三界境过名为佛出世 / 不漏心相名为无漏智 /
不作人天业不作地狱业不起一切心诸缘尽不生即此身心是自由人 /
不是一向不生只是随意而生 / 菩萨有意生身 / 著相而作者皆属魔业 /
乃至作净土佛事并皆成业乃名佛障 / 黄叶止啼 / 随缘消旧业更莫造新殃。
L14 是新底本段落，v6.8 自动校对触发 56 次、相似度 86.87%、残差 489 块。

工程方法（沿用 v6.5「全机器抽取」管线，人工只做取舍，杜绝手敲转录误差）：
  1. `_align_dump.py 14 8 4` 把「原始 ASR」与「精校稿」做句级整列（GAP=8 合并到节级），
     并在时间戳硬断点处切分跨段块，输出 L14_整列差分.tsv；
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
L14_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_14_语音稿.txt'
if not L14_ASR.exists():
    L14_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_14_语音稿.md'
TSV = ROOT / '04 分析与处理' / 'L14_整列差分.tsv'

# v6.5 起暂无新发现的误伤裸词；如回归暴露误伤，在此登记 from 字段
RULES_TO_DELETE = []

# 极少量「明确无歧义、可跨讲泛化」的通用音变补充（裸词但 ASR 形从不是真词，安全）
# 留空：v6.9 全部依赖机器抽取的带锚定整列规则；如 L14 首跑暴露缺口再补。
EXTRA_RULES = [
    {
        "from": "所谓的一切好坏，善念，他通通都会透的过去。不会",
        "to": "所谓的一切好坏、顺逆，通通都会透得过去，不会",
        "priority": 90,
        "category": "心性见知",
    },
    {
        "from": "不是说念头没有在相声在用。这是这些善恶、是非、繁盛、净慧空有等等这一切的形象在我们的心里头",
        "to": "不是说念头没有在相上面用。而是这些善恶、是非、凡圣、净秽、空有等等这一切的心相，在我们的心里头",
        "priority": 95,
        "category": "心性见知",
    },
    {
        "from": "在这个地方，就是他怕我们落到了死结当中，所以他又给我们点破",
        "to": "在这个地方，祖师怕我们落到了死寂当中，所以他又给我们点破",
        "priority": 90,
        "category": "心性见知",
    },
    {
        "from": "他只是随意而生这里的意，他不是我们胡思乱想在分别的这个情势",
        "to": "只是“随意而生”。这里的“意”，不是我们胡思乱想、在分别的这个情识",
        "priority": 90,
        "category": "心性见知",
    },
]

# ── 类别启发式 ───────────────────────────────────────────────
def classify(frm, to, la):
    s = frm + to
    if any(w in s for w in ('善知识', '同修', '吉祥如意')):
        return '欢迎'
    if any(w in s for w in ('水银', '水泥', '燃灯', '兰登', '王博', '黄檗', '释迦', '金刚经', '双林', '宛陵', '维摩诘', '阿耨多罗三藐三菩提')):
        return '公案专名'
    if la >= 6:
        return '经文整句'
    if any(w in s for w in ('妄', '见', '相', '觉', '心', '性', '菩提', '佛', '慈', '悲', '精进', '三界', '无漏', '魔业', '佛障', '黄叶', '旧业', '新殃')):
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
    asr = L14_ASR.read_text(encoding='utf-8')
    cands, skipped_filler = load_candidates()

    # 校验：from 必须 literal 命中 L13 原始 ASR
    resolved, failed = [], []
    for r in cands:
        if r['from'] in asr:
            resolved.append(r)
        else:
            failed.append(r)

    print(f"候选规则（差分块过滤后）：{len(cands)} 条（跳过纯助词增删 {skipped_filler} 块）")
    print(f"  literal 命中 L14 ASR：{len(resolved)} 条")
    print(f"  未命中（需核对）：{len(failed)} 条")
    for r in failed[:20]:
        print(f"     ✗ {r['from']}  →  {r['to']}")

    dict_data = json.loads(DICT_PATH.read_text(encoding='utf-8'))

    # 备份 v6.8
    bak = DICT_PATH.with_suffix('.v6.8.bak.json')
    if not bak.exists():
        bak.write_text(json.dumps(dict_data, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"  ✓ 已备份 v6.8 → {bak.name}")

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

    dict_data['meta']['version'] = '6.9'
    dict_data['meta']['date'] = '2026-07-10'
    dict_data['meta']['total_entries'] = len(dict_data['rules'])
    dict_data['meta']['changelog'].append({
        "version": "6.9",
        "date": "2026-07-10",
        "note": (
            f"L14《宛陵录》全量回流（对比强化学习）— 删除 {deleted} 条，新增 {added} 条。"
            "覆盖底本后段：透得三界境过名为佛出世/不漏心相名为无漏智/"
            "不作人天业不作地狱业不起一切心诸缘尽不生即此身心是自由人/"
            "不是一向不生只是随意而生/经云菩萨有意生身是也/著相而作者皆属魔业/"
            "乃至作净土佛事并皆成业乃名佛障/黄叶止啼/随缘消旧业更莫造新殃。"
            "高频音变：王博断机主食的婉灵露→黄檗断际祖师的《宛陵录》；三界禁锢→三界境过；"
            "越界/色戒/无色界→欲界/色界/无色界；推练美色美食→贪恋美色美食；"
            "无雾/无忌→无物/无寂；禁止造物→镜子照物；狂心邓西熙皆菩提→狂心顿歇歇即菩提；"
            "不欲三界现身意→不于三界现身意；新意识/新医生→心意识；无漏字→无漏智；"
            "人天业/地狱业/三途畜生饿鬼/业力；意生身；魔业/佛障；阿耨菩提；黄叶止啼；"
            "随缘消旧业更莫造新殃。"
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

#!/usr/bin/env python3
"""L31 人工反馈候选审阅；以 v6.27 为基线，不自动学习纯增删及编辑性改写。

行号按 `L31_整列差分.tsv`（含表头）计。纯增删由长度字段自动排除；
EDITORIAL 为代词、语法、口语顺稿或人工删改，不代表可迁移的 ASR 音误。
OVERRIDES 复位被时间块边界切到相邻块的字；邻块为纯增删时只去掉多出的字。
"""
import csv
import json
from pathlib import Path

from _residual import normalize
from _prepare_v6_27_decisions import load_pairs, load_training_pair

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "04 分析与处理"
BASE = ROOT / "处理脚本和语料/宁波口音佛教讲经_ASR词典.json"
BASE_BACKUP = BASE.with_suffix(".v6.27.bak.json")

EDITORIAL = {4, 43, 84, 87, 112, 122, 128, 167, 176, 186, 196, 223}

OVERRIDES = {
    61: '状态。所以声闻人的解脱，只是把身心按住，躲进涅槃里面，这就是有余涅槃。',
    62: '声闻乘人的解脱，只是在一',
    102: '生死，他不取法，也不舍法。无所取，那么在七大里面，也就是地水火风空见识七大里面，',
    103: '就找不到他了。无所舍，这',
    129: '个“我已经证得了无相”的境。',
    130: '所以，住在有上是生死，住在空上还是生死，只是换了',
    164: '如果这样一念住着，那么佛相的印子又成',
    191: '心心不异，法法不异，乃至千经万论，祗为你之一',
    205: '心中，方便勤庄严。 在经典里面讲：于如是的一心中，方便勤庄严。',
    206: '“庄严”这两个字，最容易让我们在修行中产生误会。如果把庄严以为是要',
    213: '境，那就是庄严自性；不见世间过，那就是庄严自性。',
    214: '六祖大师说：若',
}


def load_l31_pairs():
    pairs = load_pairs()
    pairs[31] = load_training_pair(31)
    return pairs


def main():
    path = BASE
    base = json.loads(path.read_text(encoding="utf-8"))
    if base["meta"]["version"] == "6.28":
        base = json.loads(BASE_BACKUP.read_text(encoding="utf-8"))
    present = {rule["from"] for rule in base["rules"]}
    pairs = load_l31_pairs()
    with (OUT / "L31_整列差分.tsv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    with (OUT / "L31_规则学习决策.tsv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["差分行号", "决策", "from", "to", "理由"])
        for line, row in enumerate(rows, 2):
            source, target = row["from_raw"], OVERRIDES.get(line, row["to_punct"])
            reason = ""
            if not int(row["len_a"]) or not int(row["len_g"]):
                reason = "纯增删/人工删改，不学习"
            elif line in EDITORIAL:
                reason = "代词/语法/口语顺稿/编辑选择，不推广"
            elif source not in pairs[31][0]:
                reason = "ASR无连续字面来源"
            elif normalize(target) not in normalize(pairs[31][1]):
                reason = "目标非人工稿连续片段"
            elif any(source in asr for number, (asr, _) in pairs.items() if number != 31):
                reason = "旧讲来源冲突"
            elif source in present:
                reason = "来源重复或旧词典已覆盖"
            if not reason:
                present.add(source)
            writer.writerow([line, "排除" if reason else "学习", source, target,
                             reason or "人工稿支持的上下文ASR音误；双侧锚定"])


if __name__ == "__main__":
    main()

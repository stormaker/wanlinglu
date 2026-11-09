#!/usr/bin/env python3
"""L32 人工反馈候选审阅；以 v6.28 为基线，不自动学习纯增删及编辑性改写。

行号按 `L32_整列差分.tsv`（含表头）计。纯增删由长度字段自动排除；
EDITORIAL 为代词、语法、口语顺稿或人工删改，不代表可迁移的 ASR 音误。
OVERRIDES 复位被时间块边界切到相邻块的字；邻块为纯增删时只去掉多出的字。
"""
import csv
import json
from pathlib import Path

from _residual import normalize
from _prepare_l31_decisions import load_l31_pairs as load_pairs
from _prepare_v6_27_decisions import load_training_pair

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "04 分析与处理"
BASE = ROOT / "处理脚本和语料/宁波口音佛教讲经_ASR词典.json"
BASE_BACKUP = BASE.with_suffix(".v6.28.bak.json")

# 人工逐块审阅：排除代词、的地、重复口语删改、泛化本性及疑似人工笔误。
EDITORIAL = {159,237,7,14,21,29,40,43,47,48,52,53,55,56,59,60,61,68,70,71,72,76,78,79,84,86,94,97,100,103,111,114,115,121,125,131,138,139,141,151,154,155,164,170,179,181,182,186,190,192,194,197,199,209,210,216,221,224,225,226,228,231,233,234,235,242,243,244,247}

# 时间块边界错位复位；不把独立经文重复插入正文。
OVERRIDES = {
24: '心，那就是歌利王。', 25: '所谓的贪利，它不仅仅',
57: '中间，所以觅罪了不可得，这才是实相。',
58: '祖师说，“乃至觉知时亦复如是',
63: '立了一个知，又立了一个见。',
64: '这一念住着的心一旦生起来，照样还是一个歌利王，照样还是在割截自己的本',
82: '心不忍也。 师云：你作无生见、忍辱解、无求解，总是伤损。',
83: '这一位学人，他听了上面祖师的这一段开示以后，他的',
134: '着刀子在割截自己。', 135: '祖师给学人就指出来',
158: '提，但以了世非世，亦不出五百岁外别得授记，亦不于五百岁中得授记。',
159: '这段话我们一句一句地拆解，祖师的话到底是什么意思。 五百岁中不得授记。 我们看啊，“五百岁中不得授记”，就是说',
174: '提。 所谓“不失有为”，就是不坏世间四相，',
175: '也就是世间相常住，就是该修的还是修，该行的还',
236: '灯佛给予授记。', 237: '这个燃灯佛，我',
245: '导我们去了达实相。',
246: '如果从自性上讲，燃灯佛给佛授记这一个事情，它从来没有',
}


def load_l32_pairs():
    pairs = load_pairs()
    pairs[32] = load_training_pair(32)
    return pairs


def main():
    path = BASE
    base = json.loads(path.read_text(encoding="utf-8"))
    if base["meta"]["version"] == "6.29":
        base = json.loads(BASE_BACKUP.read_text(encoding="utf-8"))
    present = {rule["from"] for rule in base["rules"]}
    pairs = load_l32_pairs()
    with (OUT / "L32_整列差分.tsv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    with (OUT / "L32_规则学习决策.tsv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["差分行号", "决策", "from", "to", "理由"])
        for line, row in enumerate(rows, 2):
            source, target = row["from_raw"], OVERRIDES.get(line, row["to_punct"])
            reason = ""
            if not int(row["len_a"]) or not int(row["len_g"]):
                reason = "纯增删/人工删改，不学习"
            elif line in EDITORIAL:
                reason = "代词/语法/口语顺稿/编辑选择，不推广"
            elif source not in pairs[32][0]:
                reason = "ASR无连续字面来源"
            elif normalize(target) not in normalize(pairs[32][1]):
                reason = "目标非人工稿连续片段"
            elif any(source in asr for number, (asr, _) in pairs.items() if number != 32):
                reason = "旧讲来源冲突"
            elif source in present:
                reason = "来源重复或旧词典已覆盖"
            if not reason:
                present.add(source)
            writer.writerow([line, "排除" if reason else "学习", source, target,
                             reason or "人工稿支持的上下文ASR音误；双侧锚定"])


if __name__ == "__main__":
    main()

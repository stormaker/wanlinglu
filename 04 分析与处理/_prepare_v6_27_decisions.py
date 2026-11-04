#!/usr/bin/env python3
"""L29、L30 人工精校稿更新后的候选重审；从 v6.24 基线重建决策表。

行号按各讲 `LN_整列差分.tsv`（含表头）计。纯增删由长度字段自动排除；
EDITORIAL 为代词、语法、口语顺稿或人工删改，不代表可迁移的 ASR 音误。
OVERRIDES 复位被时间块边界切到相邻块的字，复位后仍须是人工稿连续片段。
"""
import csv
import json
from pathlib import Path

from _residual import load_pair, normalize

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "04 分析与处理"
BASE = ROOT / "处理脚本和语料/宁波口音佛教讲经_ASR词典.v6.24.bak.json"
LECTURES = (29, 30)

EDITORIAL = {
    29: {
        # 与旧决策表相同 (from, to) 的继承排除
        57, 76, 77, 95, 99, 114, 115, 168, 181, 183, 192, 201, 225, 292,
        # 本轮重审
        11, 13, 20, 47, 55, 70, 117, 141, 167, 190, 195, 228, 229, 230,
        231, 233, 254, 263, 267, 269,
    },
    30: {
        15, 18, 47, 72, 80, 103, 105, 122, 131, 143, 149, 177, 195, 215,
        218, 219, 226, 232, 241, 247, 254,
        12, 35, 41, 111, 133, 256,
    },
}

OVERRIDES = {
    29: {
        35: '斥这个学人：你这是在妄生异见。',
        36: '什么叫作妄生异见？就是这个学人要的见性，是想要见一个东西',
        63: '无不是我之本性。',
        64: '所以说，六',
        103: '的状态下，才假名称之为色心不异，稍有默契。如果一旦开始有色和心的这个知解的那一刻起，如果一琢磨：哦，这就是色心不异么。',
        104: '这样子，心与色就啪的被劈成了两半。所以，“色心不异”这四个字，只是落实到',
        145: '师又在给学人一大棒。',
        146: '刚才学人在问：近的',
        271: '那就变成识了。识就缘于名色，名色就缘于六入，六入就缘于触，触就缘于受，受就缘于爱，爱就缘于取，取就缘于有，有就缘于生，生就缘于老，',
        272: '老就缘于死。生老',
    },
    30: {
        38: '头的本身，就是你无始以来的最大的无明。',
        39: '不是文殊师利菩萨本人是无明，是我们那颗心、要向外',
        74: '祖师说，有这样的',
        129: '他的名号叫净名。',
        130: '在《入不二法门品》当中，当时',
        141: '赞叹他是入最真实的不二法门了？',
        142: '师云：不二法门，即你本心也。说与不说，即有起灭。祖师在这个地',
        182: '这也不叫默然；如果用禅定来压住这个念头生起来，那也不叫作默然。',
        183: '维摩诘居士他在表的这个默然，不说话、闭嘴，是他自证的一个默然。因为在他的本',
        188: '故文殊赞叹。',
        189: '维摩诘居士在前面，他有这一种的默然，所以文殊',
    },
}


def load_training_pair(number, root=ROOT):
    return (
        (root / f"02 语音稿/黄檗祖师_宛陵录_{number}_语音稿.md").read_text(encoding="utf-8"),
        (root / f"03 精校稿/黄檗祖师_宛陵录_{number}_精校稿.md").read_text(encoding="utf-8"),
    )


def load_pairs():
    pairs = {number: load_pair(number) for number in range(1, 29)}
    for number in LECTURES:
        pairs[number] = load_training_pair(number)
    return pairs


def main():
    base = json.loads(BASE.read_text(encoding="utf-8"))
    present = {rule["from"] for rule in base["rules"]}
    pairs = load_pairs()
    for number in LECTURES:
        with (OUT / f"L{number}_整列差分.tsv").open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        with (OUT / f"L{number}_规则学习决策.tsv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter="\t")
            writer.writerow(["差分行号", "决策", "from", "to", "理由"])
            for line, row in enumerate(rows, 2):
                source = row["from_raw"]
                target = OVERRIDES[number].get(line, row["to_punct"])
                reason = ""
                if not int(row["len_a"]) or not int(row["len_g"]):
                    reason = "纯增删/人工删改，不学习"
                elif line in EDITORIAL[number]:
                    reason = "代词/语法/口语顺稿/编辑选择，不推广"
                elif source not in pairs[number][0]:
                    reason = "ASR无连续字面来源"
                elif normalize(target) not in normalize(pairs[number][1]):
                    reason = "目标非人工稿连续片段"
                elif any(source in asr for other, (asr, _) in pairs.items() if other != number):
                    reason = "旧讲来源冲突"
                elif source in present:
                    reason = "来源重复或旧词典已覆盖"
                if not reason:
                    present.add(source)
                writer.writerow([line, "排除" if reason else "学习", source, target,
                                 reason or "人工稿支持的上下文ASR音误；双侧锚定"])


if __name__ == "__main__":
    main()

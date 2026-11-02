#!/usr/bin/env python3
"""从 L29 句级差分生成可复核决策表；只排除纯增删及明确编辑性改写。"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "04 分析与处理/L29_整列差分.tsv"
TARGET = ROOT / "04 分析与处理/L29_规则学习决策.tsv"

# 行号按 TSV（含表头）计。以下是标点、代词、语法、口语顺稿或人工删改，
# 不代表可迁移的 ASR 音误；纯增删另由长度字段自动排除。
EDITORIAL = {
    10, 30, 37, 45, 47, 60, 61, 67, 68, 74, 84, 85, 87, 92, 97,
    99, 107, 117, 120, 129, 154, 167, 168, 169, 172, 173, 174, 179,
    180, 183, 186, 196, 206, 208, 211, 212, 218, 220, 225, 226, 229,
    108, 151, 155, 176, 230, 237, 238, 242, 243, 249, 255, 259, 262,
}

# 时间块边界把相邻句的字分到另一块；按人工稿连续片段复位。
OVERRIDES = {
    28: '斥这个学人：你这是在妄生异见。',
    29: '什么是叫作妄生异见？就是这个学人要的见性，是想要见一个东西',
    53: '无不是我之本性。',
    54: '所以说，六',
    132: '师又在给学人一大棒。',
    133: '刚才学人在问：近的',
    245: '那就变成识了。识就缘于名色，名色就缘于六入，六入就缘于触，触就缘于受，受就缘于爱，爱就缘于取，取就缘于有，有就缘于生，生就缘于老。',
    246: '老就缘于死。生老',
}


def main():
    with SOURCE.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    with TARGET.open("w", encoding="utf-8", newline="") as handle:
        fields = ["差分行号", "决策", "from", "to", "理由"]
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for line, row in enumerate(rows, 2):
            if not int(row["len_a"]) or not int(row["len_g"]):
                decision, reason = "排除", "纯增删或人工删改"
            elif line in EDITORIAL:
                decision, reason = "排除", "标点/代词/语法/口语顺稿，不作为ASR音误学习"
            else:
                decision, reason = "学习", "人工终校支持的上下文锚定ASR纠错"
            writer.writerow({
                "差分行号": line,
                "决策": decision,
                "from": row["from_raw"],
                "to": OVERRIDES.get(line, row["to_punct"]),
                "理由": ('重复来源，已由146行覆盖' if line == 151 else reason),
            })
    counts = {kind: sum(1 for line, row in enumerate(rows, 2)
                        if (kind == "排除") == (not int(row["len_a"]) or
                            not int(row["len_g"]) or line in EDITORIAL))
              for kind in ("学习", "排除")}
    print(f"L29 决策表：学习 {counts['学习']}，排除 {counts['排除']}，总计 {len(rows)}")


if __name__ == "__main__":
    main()

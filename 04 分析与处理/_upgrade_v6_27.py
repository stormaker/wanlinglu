#!/usr/bin/env python3
"""L29、L30 人工精校稿更新后重训：撤回 v6.25/v6.26 旧规则，从 v6.24 重建 -> v6.27。

默认预检，--apply 原子升级。
"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from _upgrade_v6_21 import classify, priority_of, sha256_of, write_json_atomically
from _residual import residual_pairs, is_hc, normalize
from asr_proofread import apply_rules, validate_dict
from _prepare_v6_27_decisions import LECTURES, OVERRIDES, load_pairs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "04 分析与处理"
DICT = ROOT / "处理脚本和语料/宁波口音佛教讲经_ASR词典.json"
BASELINE = DICT.with_suffix(".v6.24.bak.json")
BACKUP = DICT.with_suffix(".v6.26.bak.json")
BASE_HASH = "01f176870306dddc81a26d94a71e2ef83a708fe518c636bbf2dab22db1e2a0b1"
RETIRED_HASH = "28f294ae55305589e232cef13f7514e5143b7953be19d1afa29530a3a6795b3f"
HASHES = {
    "02 语音稿/黄檗祖师_宛陵录_29_语音稿.md": "b2515ba11728dff98978a3627212b3a3155dada79ea0db57f6036a6c2c8cdd9b",
    "03 精校稿/黄檗祖师_宛陵录_29_精校稿.md": "b59ae135a5b681429b1369af0c309228f4730187db751c8844a40479fde6fcd7",
    "04 分析与处理/L29_整列差分.tsv": "5b5712f77b99001fb42411c2c5224d250e39ec01b156bd7cd1937ebdb5e373f9",
    "04 分析与处理/L29_规则学习决策.tsv": "52b70981a07fc1a9588478af35e15d366c5c1206ba3bf234d46350427f4de8e3",
    "02 语音稿/黄檗祖师_宛陵录_30_语音稿.md": "a07cc732e4efed1058cf95b9c7f561fe9637e4cd0c27368744d539913a440dce",
    "03 精校稿/黄檗祖师_宛陵录_30_精校稿.md": "1ca9cc902ec40ff1bd5d53e3267f60f34baccda9f84feb2bedaae2165a39ed6d",
    "04 分析与处理/L30_整列差分.tsv": "af18b6d61cde032e02d0922ef72cbd31af74bc669117ea90bb41682fc310ce74",
    "04 分析与处理/L30_规则学习决策.tsv": "88e75eb6d215b3619809a7541d005f9b7b5ef1e47cbe083cbe14cb1e2fa73c45",
}


def check_inputs():
    for name, digest in HASHES.items():
        if sha256_of(ROOT / name) != digest:
            raise ValueError(f"训练输入或审阅决策已变更：{name}")


def provenance(number):
    return {
        "lecture": number,
        "asr_sha256": HASHES[f"02 语音稿/黄檗祖师_宛陵录_{number}_语音稿.md"],
        "gold_sha256": HASHES[f"03 精校稿/黄檗祖师_宛陵录_{number}_精校稿.md"],
        "decisions_sha256": HASHES[f"04 分析与处理/L{number}_规则学习决策.tsv"],
        "diff_sha256": HASHES[f"04 分析与处理/L{number}_整列差分.tsv"],
        "baseline_sha256": BASE_HASH,
    }


def metric(asr, gold, rules):
    ratio, blocks, count, residuals, _, _ = residual_pairs(asr, gold, rules)
    return [ratio, blocks, sum(is_hc(a, g) for a, g, _ in residuals), count]


def check_live_dictionary(initial_hash, candidate):
    current_bytes = DICT.read_bytes()
    if hashlib.sha256(current_bytes).hexdigest() != initial_hash:
        raise ValueError("回归期间活动词典已变更；拒绝覆盖")
    current = json.loads(current_bytes)
    if current["meta"]["version"] == "6.27" and current != candidate:
        raise ValueError("活动 v6.27 含后续修订；拒绝覆盖")


def learn_lecture(number, pairs, present):
    with (OUT / f"L{number}_整列差分.tsv").open(encoding="utf-8") as handle:
        raw_rows = list(csv.DictReader(handle, delimiter="\t"))
    with (OUT / f"L{number}_规则学习决策.tsv").open(encoding="utf-8") as handle:
        decisions = list(csv.DictReader(handle, delimiter="\t"))
    if len(raw_rows) != len(decisions):
        raise ValueError(f"L{number} 差分与审阅决策条数不一致")
    learned = []
    for line, (raw, row) in enumerate(zip(raw_rows, decisions), 2):
        source, target = row["from"], row["to"]
        if (int(row["差分行号"]) != line or source != raw["from_raw"]
                or target != OVERRIDES[number].get(line, raw["to_punct"])):
            raise ValueError(f"L{number} 差分与决策不一致：{line}")
        if row["决策"] not in {"学习", "排除", "待核"}:
            raise ValueError(f"L{number} 未知审阅决策：{line}")
        if row["决策"] != "学习":
            continue
        if not int(raw["len_a"]) or not int(raw["len_g"]):
            raise ValueError(f"L{number} 禁止学习纯增删：{line}")
        if source not in pairs[number][0]:
            raise ValueError(f"L{number} ASR 无字面命中：{line}")
        if not target or normalize(target) not in normalize(pairs[number][1]):
            raise ValueError(f"L{number} 目标不是人工稿连续片段：{line}")
        if any(source in asr for other, (asr, _) in pairs.items() if other != number):
            raise ValueError(f"L{number} 他讲来源冲突：{line}")
        if source in present:
            raise ValueError(f"L{number} 来源已存在：{line}")
        learned.append({
            "from": source,
            "to": target,
            "priority": priority_of(source),
            "category": classify(source, target),
            "context_anchored": True,
            "source_lecture": number,
            "learned_version": "6.27",
        })
        present.add(source)
    return learned, Counter(row["决策"] for row in decisions)


def build_rules(base, pairs):
    rules = list(base["rules"])
    present = {rule["from"] for rule in rules}
    learned, decisions = {}, {}
    for number in LECTURES:
        learned[number], decisions[number] = learn_lecture(number, pairs, present)
        first = len(rules)
        rules += learned[number]
        _, stats, _, _ = apply_rules(pairs[number][0], rules)
        silent = [rule["from"] for index, rule in enumerate(rules[first:], first) if index not in stats]
        if silent:
            raise ValueError(f"L{number} 新锚定规则生产不可达：{silent}")
    return rules, learned, decisions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    check_inputs()
    live_bytes = DICT.read_bytes()
    live_hash = hashlib.sha256(live_bytes).hexdigest()
    live = json.loads(live_bytes)
    if live["meta"]["version"] not in {"6.26", "6.27"}:
        raise ValueError("活动词典版本不支持；禁止覆盖更新版本")
    if live["meta"]["version"] == "6.26" and live_hash != RETIRED_HASH:
        raise ValueError("活动 v6.26 与撤回对象哈希不符；拒绝覆盖")
    if sha256_of(BASELINE) != BASE_HASH:
        raise ValueError("v6.24 基线哈希不匹配")
    if BACKUP.exists() and sha256_of(BACKUP) != RETIRED_HASH:
        raise ValueError("v6.26 备份冲突")
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    validate_dict(base)
    retired = json.loads((BACKUP if live["meta"]["version"] == "6.27" else DICT).read_text(encoding="utf-8"))
    pairs = load_pairs()
    rules, learned, decisions = build_rules(base, pairs)
    before, retired_metric, after, output_hashes = {}, {}, {}, {}
    for number, (asr, gold) in pairs.items():
        before[number], after[number] = metric(asr, gold, base["rules"]), metric(asr, gold, rules)
        if (after[number][0] < before[number][0] - 1e-12 or
                after[number][1] > before[number][1] or after[number][2] > before[number][2]):
            raise ValueError(f"L{number} 回归退化：{before[number]} -> {after[number]}")
        old, new = apply_rules(asr, base["rules"])[0], apply_rules(asr, rules)[0]
        if number not in LECTURES and old != new:
            raise ValueError(f"L{number} 旧讲输出改变")
        output_hashes[number] = {
            "before": hashlib.sha256(old.encode()).hexdigest(),
            "after": hashlib.sha256(new.encode()).hexdigest(),
        }
    for number in LECTURES:
        retired_metric[number] = metric(*pairs[number], retired["rules"])
        if after[number][0] <= before[number][0]:
            raise ValueError(f"L{number} 未改善")
    base["rules"] = rules
    base["meta"].update(
        version="6.27", date="2026-11-04", total_entries=len(rules),
        source="黄檗祖师《宛陵录》第 1-30 讲 ASR 与人工精校差异归纳",
    )
    base["meta"]["feedback_training"] = provenance(30)
    base["meta"]["feedback_training_batch"] = [provenance(number) for number in LECTURES]
    counts = "、".join(f"L{number} {len(learned[number])} 条" for number in LECTURES)
    base["meta"]["changelog"].append({
        "version": "6.27", "date": "2026-11-04",
        "note": f"L29、L30 人工精校稿更新后重训：撤回 v6.25/v6.26 旧规则，从 v6.24 重建 {counts}"
                "上下文锚定规则；排除纯增删与编辑性顺稿；L1-28 输出逐字不变。",
    })
    validate_dict(base)
    check_inputs()
    check_live_dictionary(live_hash, base)
    result = {
        "base_version": "6.24", "retired_version": "6.26", "target_version": "6.27",
        "base_sha256": BASE_HASH, "retired_sha256": RETIRED_HASH,
        "training_hashes": HASHES,
        "learned": {number: len(learned[number]) for number in LECTURES},
        "decisions": {number: dict(decisions[number]) for number in LECTURES},
        "total": len(rules), "before": before, "retired": retired_metric, "after": after,
        "old_outputs_identical": True, "output_hashes": output_hashes,
    }
    write_json_atomically(OUT / "L29-30_v6.27回归指标.json", result)
    if args.apply:
        check_live_dictionary(live_hash, base)
        if not BACKUP.exists():
            BACKUP.write_bytes(live_bytes)
        write_json_atomically(DICT, base)
        validate_dict(json.loads(DICT.read_text(encoding="utf-8")))
    for number in LECTURES:
        print(f"L{number}: v6.24 {before[number]} | v6.26 {retired_metric[number]} -> v6.27 {after[number]}")
    print(f"新增锚定 {counts}，总数 {len(rules)}；" + ("已升级" if args.apply else "预检通过"))


if __name__ == "__main__":
    main()

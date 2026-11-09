#!/usr/bin/env python3
"""L32 人工反馈规则学习：v6.28 -> v6.29；默认预检，--apply 原子升级。"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from _upgrade_v6_21 import classify, priority_of, sha256_of, write_json_atomically
from _residual import residual_pairs, is_hc, normalize
from asr_proofread import apply_rules, validate_dict
from _prepare_l32_decisions import OVERRIDES, load_l32_pairs

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "04 分析与处理"
DICT = ROOT / "处理脚本和语料/宁波口音佛教讲经_ASR词典.json"
BACKUP = DICT.with_suffix(".v6.28.bak.json")
BASE_HASH = 'c4ea5882dbacca3d8df7d4c916f442952048f7e5f7155ede7de175dbd6221fb2'
HASHES = {
    "02 语音稿/黄檗祖师_宛陵录_32_语音稿.md": "c8e807dcb9314532e216e3d254512cee6af8c03b79c216c1882f3e7cbd7ceb9d",
    "03 精校稿/黄檗祖师_宛陵录_32_精校稿.md": "5f0918d9a5a0b7506263d69b35a6c54095635165c0b1793984c650ceab188c5a",
    "04 分析与处理/L32_整列差分.tsv": "0cc1e0727cfb9b338849f1726e7ca53a1ec790fd65b437dc2eb88d5247500b26",
    "04 分析与处理/L32_规则学习决策.tsv": "2b9d05f441d0e767be8d45e6c03c2498fa6c1989456b1e2e5095291d672e95a8"
}


GUARD_RULES = []
GUARD_LECTURES = set()

def check_inputs():
    for name, digest in HASHES.items():
        if sha256_of(ROOT / name) != digest:
            raise ValueError(f"训练输入或审阅决策已变更：{name}")


def load_training_pair():
    return (
        (ROOT / "02 语音稿/黄檗祖师_宛陵录_32_语音稿.md").read_text(encoding="utf-8"),
        (ROOT / "03 精校稿/黄檗祖师_宛陵录_32_精校稿.md").read_text(encoding="utf-8"),
    )


def metric(asr, gold, rules):
    ratio, blocks, count, residuals, _, _ = residual_pairs(asr, gold, rules)
    return [ratio, blocks, sum(is_hc(a, g) for a, g, _ in residuals), count]


def check_live_dictionary(initial_hash, candidate):
    current_bytes = DICT.read_bytes()
    if hashlib.sha256(current_bytes).hexdigest() != initial_hash:
        raise ValueError("回归期间活动词典已变更；拒绝覆盖")
    current = json.loads(current_bytes)
    if current["meta"]["version"] == "6.29" and current != candidate:
        raise ValueError("活动 v6.29 含后续修订；拒绝覆盖")


def build_rules(base, pairs):
    rules = list(base["rules"])
    present = {rule["from"] for rule in rules}
    with (OUT / "L32_整列差分.tsv").open(encoding="utf-8") as handle:
        raw_rows = list(csv.DictReader(handle, delimiter="\t"))
    with (OUT / "L32_规则学习决策.tsv").open(encoding="utf-8") as handle:
        decisions = list(csv.DictReader(handle, delimiter="\t"))
    if len(raw_rows) != len(decisions):
        raise ValueError("差分与审阅决策条数不一致")
    learned = []
    for line, (raw, row) in enumerate(zip(raw_rows, decisions), 2):
        source, target = row["from"], row["to"]
        if int(row["差分行号"]) != line or source != raw["from_raw"] or target != OVERRIDES.get(line, raw["to_punct"]):
            raise ValueError(f"差分与决策不一致：{line}")
        if row["决策"] not in {"学习", "排除", "待核"}:
            raise ValueError(f"未知审阅决策：{line}")
        if row["决策"] != "学习":
            continue
        if not int(raw["len_a"]) or not int(raw["len_g"]):
            raise ValueError(f"禁止学习纯增删：{line}")
        if source not in pairs[32][0]:
            raise ValueError(f"ASR 无字面命中：{line}")
        if not target or normalize(target) not in normalize(pairs[32][1]):
            raise ValueError(f"目标不是人工稿连续片段：{line}")
        if any(source in asr for number, (asr, _) in pairs.items() if number != 32):
            raise ValueError(f"旧讲来源冲突：{line}")
        if source in present:
            raise ValueError(f"来源已存在：{line}")
        learned.append({
            "from": source,
            "to": target,
            "priority": priority_of(source),
            "category": classify(source, target),
            "context_anchored": True,
            "source_lecture": 32,
            "learned_version": "6.29",
        })
        present.add(source)
    rules += learned + GUARD_RULES
    _, stats, _, _ = apply_rules(pairs[32][0], rules)
    first = len(base["rules"])
    silent = [rule["from"] for index, rule in enumerate(rules[first:first + len(learned)], first)
              if index not in stats]
    for number in GUARD_LECTURES:
        _, guard_stats, _, _ = apply_rules(pairs[number][0], rules)
        silent += [rule["from"] for index, rule in enumerate(rules[first + len(learned):], first + len(learned))
                   if index not in guard_stats]
    if silent:
        raise ValueError(f"新锚定规则生产不可达：{silent}")
    return rules, learned, Counter(row["决策"] for row in decisions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    check_inputs()
    live_bytes = DICT.read_bytes()
    live_hash = hashlib.sha256(live_bytes).hexdigest()
    live = json.loads(live_bytes)
    if live["meta"]["version"] not in {"6.28", "6.29"}:
        raise ValueError("活动词典版本不支持；禁止覆盖更新版本")
    base_path = BACKUP if live["meta"]["version"] == "6.29" else DICT
    if sha256_of(base_path) != BASE_HASH:
        raise ValueError("v6.28 基线哈希不匹配")
    if BACKUP.exists() and sha256_of(BACKUP) != BASE_HASH:
        raise ValueError("备份冲突")
    base = json.loads(base_path.read_text(encoding="utf-8"))
    validate_dict(base)
    pairs = load_l32_pairs()
    rules, learned, decisions = build_rules(base, pairs)
    before, after, output_hashes = {}, {}, {}
    for number, (asr, gold) in pairs.items():
        before[number], after[number] = metric(asr, gold, base["rules"]), metric(asr, gold, rules)
        if (after[number][0] < before[number][0] - 1e-12 or
                after[number][1] > before[number][1] or after[number][2] > before[number][2]):
            raise ValueError(f"L{number} 回归退化：{before[number]} -> {after[number]}")
        old, new = apply_rules(asr, base["rules"])[0], apply_rules(asr, rules)[0]
        if number != 32 and number not in GUARD_LECTURES and old != new:
            raise ValueError(f"L{number} 旧讲输出改变")
        output_hashes[number] = {
            "before": hashlib.sha256(old.encode()).hexdigest(),
            "after": hashlib.sha256(new.encode()).hexdigest(),
        }
    for number in GUARD_LECTURES:
        if after[number][0] <= before[number][0]:
            raise ValueError(f"L{number} 保护规则未改善")
    if after[32][0] <= before[32][0]:
        raise ValueError("L32 未改善")
    base["rules"] = rules
    base["meta"].update(
        version="6.29", date="2026-11-09", total_entries=len(rules),
        source="黄檗祖师《宛陵录》第 1-32 讲 ASR 与人工精校差异归纳",
    )
    base["meta"]["feedback_training"] = {
        "lecture": 32,
        "asr_sha256": HASHES["02 语音稿/黄檗祖师_宛陵录_32_语音稿.md"],
        "gold_sha256": HASHES["03 精校稿/黄檗祖师_宛陵录_32_精校稿.md"],
        "decisions_sha256": HASHES["04 分析与处理/L32_规则学习决策.tsv"],
        "diff_sha256": HASHES["04 分析与处理/L32_整列差分.tsv"],
        "baseline_sha256": BASE_HASH,
    }
    history = [item for item in base["meta"].pop("feedback_training_batch", [])
               + base["meta"].get("feedback_training_history", []) if item["lecture"] != 32]
    base["meta"]["feedback_training_history"] = sorted(
        {item["lecture"]: item for item in history}.values(), key=lambda item: item["lecture"]
    ) + [base["meta"]["feedback_training"]]
    base["meta"]["changelog"].append({
        "version": "6.29", "date": "2026-11-09",
        "note": f"L32 人工终校回流 {len(learned)} 条上下文锚定规则；排除纯增删与编辑性顺稿；"
                "绑定训练输入及审阅决策哈希；保留 feedback_training_history；L1-31 输出逐字不变。",
    })
    validate_dict(base)
    check_inputs()
    check_live_dictionary(live_hash, base)
    result = {
        "base_version": "6.28", "target_version": "6.29", "base_sha256": BASE_HASH,
        "training_hashes": HASHES, "learned": len(learned), "decisions": dict(decisions),
        "total": len(rules), "before": before, "after": after,
        "old_outputs_identical": True, "output_hashes": output_hashes,
    }
    write_json_atomically(OUT / "L32_v6.29回归指标.json", result)
    if args.apply:
        check_live_dictionary(live_hash, base)
        if not BACKUP.exists():
            BACKUP.write_bytes(base_path.read_bytes())
        write_json_atomically(DICT, base)
        validate_dict(json.loads(DICT.read_text(encoding="utf-8")))
    print(f"L32: {before[32]} -> {after[32]}")
    print(f"新增锚定 {len(learned)}，总数 {len(rules)}；" + ("已升级" if args.apply else "预检通过"))


if __name__ == "__main__":
    main()

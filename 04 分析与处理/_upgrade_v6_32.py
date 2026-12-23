#!/usr/bin/env python3
"""回流 L35 人工精校：v6.31 → v6.32。默认预检，--apply 发布词典。"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from _align_dump import TIMED_PREFIX
from _prepare_l33_decisions import load_l33_pairs
from _residual import is_hc, normalize, residual_pairs
from _upgrade_v6_21 import classify, priority_of, sha256_of, write_json_atomically
from _upgrade_v6_30 import metric
from _upgrade_v6_31 import ASR as ASR34, GOLD as GOLD34, HASHES as HASHES34, load_rows
from asr_proofread import apply_rules, validate_dict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "04 分析与处理"
DICT = ROOT / "处理脚本和语料/宁波口音佛教讲经_ASR词典.json"
BACKUP = DICT.with_suffix(".v6.31.bak.json")
ASR = ROOT / "02 语音稿/黄檗祖师_宛陵录_35_语音稿_时间轴.txt"
GOLD = ROOT / "03 精校稿/黄檗祖师_宛陵录_35_精校稿.md"
DIFF = OUT / "L35_整列差分.tsv"
DECISIONS = OUT / "L35_规则学习决策.tsv"
BASE_HASH = "2f9484a525b65c26b09db0834ec2bbe7e81a584244979a4bef2ed084a614c24a"
HASHES = {
    ASR: "9f43e18f6598d4e49bc228339b427c2b9c506b5f7a182a01beccb4450b925b78",
    GOLD: "06f0a24b9f13609fd78c01f9c2dc3dc449bd645215b3cb2714ea71ce7459e82d",
    DIFF: "f7d1876a1bebe8876a1d040e5e635d09a02ed9b221add26c0cd24c8ae362c34e",
    DECISIONS: "240afc74c0c47e1d593d689049580b1df9e8d51af8fe59d49806ec0133cb27f2",
}


def check_inputs():
    for path, digest in {**HASHES, ASR34: HASHES34[ASR34], GOLD34: HASHES34[GOLD34]}.items():
        if sha256_of(path) != digest:
            raise ValueError(f"训练输入或审阅记录已变更：{path}")


def load_training_pair():
    return ASR.read_text(encoding="utf-8"), GOLD.read_text(encoding="utf-8")


def build_rules(baseline, asr, gold, old_pairs):
    diffs, decisions = load_rows(DIFF), load_rows(DECISIONS)
    if len(diffs) != len(decisions):
        raise ValueError("差分与审阅决策条数不一致")
    gold = normalize(gold)
    segments = TIMED_PREFIX.sub("", asr).splitlines()
    present = {rule["from"] for rule in baseline}
    learned = []
    for line, (diff, row) in enumerate(zip(diffs, decisions), 2):
        decision = row["决策"]
        if int(row["差分行号"]) != line or decision not in {"学习", "排除", "待核"}:
            raise ValueError(f"差分与审阅决策不一致：{line}")
        if decision != "学习":
            continue
        source, target = row["from"], row["to"]
        if not int(diff["len_a"]) or not int(diff["len_g"]):
            raise ValueError(f"禁止学习纯增删：{line}")
        source_norm = normalize(source)
        diff_source = diff["from_raw"]
        matches = [segment for segment in segments if source and source in segment]
        if (not (source in diff_source or diff_source in source)
                or asr.count(source) != 1 or len(matches) != 1
                or (len(source_norm) < 8 and source_norm != normalize(matches[0]))):
            raise ValueError(f"训练来源缺少可定位的唯一上下文：{line}")
        target_norm = normalize(target)
        if not target_norm or target_norm not in gold or target_norm == source_norm:
            raise ValueError(f"修订与可学习的人工稿片段不符：{line}")
        if source in present or any(source in text for text, _ in old_pairs.values()):
            raise ValueError(f"训练来源重复或命中旧讲：{line}")
        present.add(source)
        learned.append({
            "from": source,
            "to": target,
            "priority": priority_of(source),
            "category": classify(source, target),
            "context_anchored": True,
            "source_lecture": 35,
            "learned_version": "6.32",
        })
    rules = baseline + learned
    revised, stats, _, _ = apply_rules(asr, rules)
    for index, rule in enumerate(learned, len(baseline)):
        if stats.get(index) != 1 or rule["to"] not in revised:
            raise ValueError(f"新规则未在生产顺序中唯一命中：{rule['from']}")
    return rules, revised, Counter(row["决策"] for row in decisions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    check_inputs()
    live = DICT.read_bytes()
    live_version = json.loads(live)["meta"]["version"]
    if live_version not in {"6.31", "6.32"}:
        raise ValueError("当前词典版本不适用")
    base_bytes = BACKUP.read_bytes() if live_version == "6.32" else live
    if hashlib.sha256(base_bytes).hexdigest() != BASE_HASH:
        raise ValueError("v6.31 基线哈希不匹配")
    if BACKUP.exists() and sha256_of(BACKUP) != BASE_HASH:
        raise ValueError("v6.31 备份冲突")

    candidate = json.loads(base_bytes)
    validate_dict(candidate)
    baseline = candidate["rules"]
    old_pairs = load_l33_pairs()
    old_pairs[34] = (ASR34.read_text(encoding="utf-8"), GOLD34.read_text(encoding="utf-8"))
    if set(old_pairs) != set(range(1, 35)):
        raise ValueError("L1–34 回归语料不完整")
    asr, gold = load_training_pair()
    rules, revised, decisions = build_rules(baseline, asr, gold, old_pairs)
    learned = len(rules) - len(baseline)

    before, after, output_hashes = {}, {}, {}
    for number, (old_asr, old_gold) in old_pairs.items():
        old = apply_rules(old_asr, baseline)[0]
        new = apply_rules(old_asr, rules)[0]
        if old != new:
            raise ValueError(f"L{number} 旧讲输出改变")
        before[number] = metric(old_asr, old_gold, baseline)
        after[number] = metric(old_asr, old_gold, rules)
        if before[number] != after[number]:
            raise ValueError(f"L{number} 旧讲回归指标改变")
        output_hashes[number] = {
            "before": hashlib.sha256(old.encode()).hexdigest(),
            "after": hashlib.sha256(new.encode()).hexdigest(),
        }

    if TIMED_PREFIX.findall(asr) != TIMED_PREFIX.findall(revised):
        raise ValueError("L35 句级时间轴改变")
    before[35] = metric(asr, gold, baseline)
    after[35] = metric(asr, gold, rules)
    if not learned or after[35][0] <= before[35][0] or any(
        new >= old for new, old in zip(after[35][1:3], before[35][1:3])
    ):
        raise ValueError(f"L35 回归指标未全部改善：{before[35]} → {after[35]}")
    output_hashes[35] = {
        "before": hashlib.sha256(apply_rules(asr, baseline)[0].encode()).hexdigest(),
        "after": hashlib.sha256(revised.encode()).hexdigest(),
    }

    candidate["rules"] = rules
    meta = candidate["meta"]
    meta.update(
        version="6.32", date="2026-11-26", total_entries=len(rules),
        source="黄檗祖师《宛陵录》第 1–35 讲 ASR 与人工精校差异归纳",
    )
    feedback = {
        "lecture": 35,
        "asr_sha256": HASHES[ASR],
        "gold_sha256": HASHES[GOLD],
        "decisions_sha256": HASHES[DECISIONS],
        "diff_sha256": HASHES[DIFF],
        "baseline_sha256": BASE_HASH,
    }
    meta["feedback_training"] = feedback
    meta["feedback_training_history"].append(feedback)
    meta["changelog"].append({
        "version": "6.32", "date": "2026-11-26",
        "note": f"L35 回流 {learned} 条上下文锚定规则，绑定人工稿及审阅哈希。"
                "学习无碍慧、劫火烧海底、除粪器和临济义玄等语境，L1–34 输出逐字一致。",
    })
    validate_dict(candidate)
    check_inputs()
    if DICT.read_bytes() != live or (live_version == "6.32" and candidate != json.loads(live)):
        raise ValueError("活动词典已变更或含后续修订")

    result = {
        "base_version": "6.31", "target_version": "6.32", "base_sha256": BASE_HASH,
        "training_hashes": {str(path.relative_to(ROOT)): digest for path, digest in HASHES.items()},
        "learned": learned, "decisions": dict(decisions), "total": len(rules),
        "metric_columns": ["similarity", "residual_blocks", "high_confidence_residuals",
                           "total_replacements"],
        "before": before, "after": after, "old_outputs_identical": True,
        "output_hashes": output_hashes,
        "timed_segments": len(TIMED_PREFIX.findall(asr)),
    }
    if args.apply:
        if not BACKUP.exists():
            with BACKUP.open("xb") as handle:
                handle.write(base_bytes)
        write_json_atomically(DICT, candidate)
        result["dictionary_sha256"] = sha256_of(DICT)
        write_json_atomically(OUT / "L35_v6.32回归指标.json", result)
        _, _, _, residuals, _, _ = residual_pairs(asr, gold, rules)
        with (OUT / "L35_v6.32残差复核.tsv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
            writer.writerow(["自动校对残片", "人工精校片段", "自动校对语境", "符合高置信筛选"])
            writer.writerows((a, g, context, int(is_hc(a, g))) for a, g, context in residuals)
    print(f"L35: {before[35]} → {after[35]}")
    print(f"L1–34 输出逐字一致；新增 {learned}，共 {len(rules)} 条。"
          + ("已升级" if args.apply else "预检通过"))


if __name__ == "__main__":
    main()

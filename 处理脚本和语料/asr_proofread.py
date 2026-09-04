#!/usr/bin/env python3
"""
宁波口音佛教讲经 ASR 自动校对工具 v1.4

用法：
    python3 asr_proofread.py <input.txt> [output.txt]
    python3 asr_proofread.py <input.txt> --report   # 仅生成校对报告，不修改

依赖：
    宁波口音佛教讲经_ASR词典.json （需与本脚本在同一目录）

工作流：
    Step 1: 按 priority 从高到低，逐条全局替换
    Step 2: 输出修订版 + 校对报告（哪些规则触发、各触发几次）
    Step 3: 高风险规则（带 warning 字段）单独列出，提示人工复核
"""
import json
import sys
import os
import re
import hashlib
from collections import defaultdict
from pathlib import Path


def load_dict(dict_path):
    with open(dict_path, 'r', encoding='utf-8') as f:
        dictionary = json.load(f)
    validate_dict(dictionary)
    return dictionary


def validate_dict(dictionary):
    """在替换前验证词典结构，避免损坏或不完整词典静默产出错误稿件。"""
    if not isinstance(dictionary, dict) or not isinstance(dictionary.get('meta'), dict):
        raise ValueError('词典缺少 meta 对象')
    rules = dictionary.get('rules')
    if not isinstance(rules, list):
        raise ValueError('词典缺少 rules 数组')
    expected = dictionary['meta'].get('total_entries')
    if expected != len(rules):
        raise ValueError(
            f"词典条数不一致：meta.total_entries={expected}，rules={len(rules)}"
        )
    required = {'from', 'to', 'priority', 'category'}
    seen_sources = {}
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError(f"词典第 {index + 1} 条不是对象")
        missing = required - set(rule)
        if missing:
            raise ValueError(f"词典第 {index + 1} 条缺少字段：{sorted(missing)}")
        if not isinstance(rule['from'], str) or not rule['from']:
            raise ValueError(f"词典第 {index + 1} 条 from 为空或不是字符串")
        if not isinstance(rule['to'], str):
            raise ValueError(f"词典第 {index + 1} 条 to 不是字符串")
        if not rule['to'] and not rule.get('_') and not rule.get('warning'):
            raise ValueError(
                f"词典第 {index + 1} 条 to 为空，自动删文规则必须带 warning"
            )
        if not isinstance(rule['priority'], int):
            raise ValueError(f"词典第 {index + 1} 条 priority 不是整数")
        if 'context_anchored' in rule and not isinstance(rule['context_anchored'], bool):
            raise ValueError(
                f"词典第 {index + 1} 条 context_anchored 必须是布尔值"
            )
        if 'source_lecture' in rule and (
            not isinstance(rule['source_lecture'], int) or rule['source_lecture'] < 1
        ):
            raise ValueError(
                f"词典第 {index + 1} 条 source_lecture 必须是正整数"
            )
        if 'learned_version' in rule and (
            not isinstance(rule['learned_version'], str) or not rule['learned_version']
        ):
            raise ValueError(
                f"词典第 {index + 1} 条 learned_version 必须是非空字符串"
            )
        has_source_lecture = 'source_lecture' in rule
        has_learned_version = 'learned_version' in rule
        if has_source_lecture != has_learned_version:
            raise ValueError(
                f"词典第 {index + 1} 条来源元数据必须同时包含 "
                "source_lecture 和 learned_version"
            )
        if rule.get('context_anchored') and not has_source_lecture:
            raise ValueError(
                f"词典第 {index + 1} 条上下文锚定规则缺少来源元数据"
            )
        previous = seen_sources.get(rule['from'])
        if previous is not None:
            raise ValueError(
                f"词典第 {index + 1} 条重复 from：{rule['from']!r}"
                f"（首次出现于第 {previous} 条）"
            )
        seen_sources[rule['from']] = index + 1


def resolve_input_path(input_path):
    """输入路径不存在时，在同名 .txt/.md 之间自动回退。"""
    if os.path.exists(input_path):
        return input_path, False
    base, ext = os.path.splitext(input_path)
    alternate_ext = {'.txt': '.md', '.md': '.txt'}.get(ext.lower())
    if alternate_ext:
        alternate = base + alternate_ext
        if os.path.exists(alternate):
            return alternate, True
    return input_path, False


def audit_input_identity(input_path):
    """计算输入 SHA-256，并查找同目录中其他讲次的逐字重复稿。

    同一讲次的 .txt/.md 双格式存档不视为误用；不同讲次之间
    哈希相同时返回预警清单，供新讲首跑前核对。
    """
    current = Path(input_path)
    payload = current.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    lecture_match = re.search(r'_(\d+)_语音稿$', current.stem)
    lecture = lecture_match.group(1) if lecture_match else None
    duplicates = []
    for candidate in sorted(current.parent.glob('*_语音稿.*')):
        if candidate == current or candidate.suffix.lower() not in {'.txt', '.md'}:
            continue
        candidate_match = re.search(r'_(\d+)_语音稿$', candidate.stem)
        candidate_lecture = candidate_match.group(1) if candidate_match else None
        if lecture is not None and candidate_lecture == lecture:
            continue
        if hashlib.sha256(candidate.read_bytes()).hexdigest() == digest:
            duplicates.append(str(candidate))
    return digest, duplicates


def find_occurrence_contexts(text, needle, context_chars=18, limit=5):
    """返回规则命中的行列与简短上下文，用于高风险人工复核。"""
    contexts = []
    start = 0
    while len(contexts) < limit:
        index = text.find(needle, start)
        if index < 0:
            break
        line = text.count('\n', 0, index) + 1
        line_start = text.rfind('\n', 0, index) + 1
        column = index - line_start + 1
        snippet_start = max(0, index - context_chars)
        snippet_end = min(len(text), index + len(needle) + context_chars)
        snippet = re.sub(r'\s+', ' ', text[snippet_start:snippet_end]).strip()
        contexts.append((line, column, snippet))
        start = index + max(1, len(needle))
    return contexts


def apply_rules(text, rules):
    """
    按优先级排序后逐条替换。
    返回：(修订文本, 触发统计 {rule_idx: count}, 触发顺序列表)
    """
    # 同优先级内，显式标记的上下文锚定规则先于历史规则执行；锚定规则之间
    # 再按 source 长度降序，避免短规则抢先改坏长上下文。未标记的历史规则
    # 仍保持词典原始顺序，确保执行策略升级不会扰动既有回归基线。
    sorted_rules = sorted(
        enumerate(rules),
        key=lambda x: (
            -x[1]['priority'],
            -int(x[1].get('context_anchored', False)),
            -len(x[1]['from']) if x[1].get('context_anchored', False) else 0,
        ),
    )
    stats = defaultdict(int)
    triggered_warnings = []
    protected_outputs = []

    for idx, rule in sorted_rules:
        # 跳过 "_" 标记的"仅记录"条目
        if rule.get('_'):
            continue
        if rule['from'] == rule['to']:
            continue
        # 计数 + 替换
        count = text.count(rule['from'])
        if count > 0:
            warning_contexts = None
            if rule.get('warning'):
                warning_contexts = find_occurrence_contexts(text, rule['from'])
                # 上下文锚定规则会暂时以私用区字符保护输出。高风险报告应展示
                # 人可读的修订上下文，不能泄露内部占位符。
                warning_contexts = [
                    (
                        line,
                        column,
                        _restore_protected_text(snippet, protected_outputs),
                    )
                    for line, column, snippet in warning_contexts
                ]
            if rule.get('context_anchored'):
                # 上下文规则的 target 已由人工精校稿确定，不应再被后续低优先级
                # 裸词规则二次改写。先以私用区字符占位，全部规则结束后恢复。
                marker = chr(0xF0000 + len(protected_outputs))
                if marker in text:
                    raise ValueError('上下文规则保护占位符与输入文本冲突')
                text = text.replace(rule['from'], marker)
                protected_outputs.append((marker, rule['to']))
            else:
                text = text.replace(rule['from'], rule['to'])
            stats[idx] = count
            if rule.get('warning'):
                triggered_warnings.append((rule, count, warning_contexts))

    for marker, target in protected_outputs:
        text = text.replace(marker, target)

    return text, stats, triggered_warnings, sorted_rules


def _restore_protected_text(text, protected_outputs):
    """仅供报告展示：把当前已保护的上下文目标恢复为可读文本。"""
    for marker, target in protected_outputs:
        text = text.replace(marker, target)
    return text


def make_report(
    stats, sorted_rules, warnings, total_chars, dict_meta=None, input_meta=None
):
    """生成 Markdown 校对报告"""
    dict_meta = dict_meta or {}
    input_meta = input_meta or {}
    lines = [
        "# ASR 校对报告",
        "",
        f"- 词典版本：v{dict_meta.get('version', 'unknown')}（{dict_meta.get('date', 'unknown')}）",
        f"- 总字数：{total_chars}",
        f"- 输入 SHA-256：`{input_meta.get('sha256', 'unknown')}`",
        f"- 触发规则数：{len(stats)} / "
        f"{sum(1 for _, r in sorted_rules if not r.get('_') and r['from'] != r['to'])} "
        "条可用规则",
        f"- 总替换次数：{sum(stats.values())}",
        "",
    ]
    duplicates = input_meta.get('duplicates') or []
    if duplicates:
        lines += [
            "## ⚠️ 重复讲稿预警",
            "",
            "当前输入与以下其他讲次文件逐字相同，新讲首跑前必须核对：",
            "",
        ]
        lines.extend(f"- `{path}`" for path in duplicates)
        lines.append("")
    lines += [
        "## 一、触发的规则（按优先级）",
        "",
        "| 优先级 | 类别 | ASR | 修订为 | 次数 |",
        "|---|---|---|---|---|",
    ]
    for idx, rule in sorted_rules:
        if idx in stats:
            lines.append(
                f"| P{rule['priority']} | {rule['category']} | `{rule['from']}` | `{rule['to']}` | {stats[idx]} |"
            )

    if warnings:
        lines += [
            "",
            "## 二、⚠️ 高风险规则触发（需人工复核）",
            "",
            "以下规则带有 `warning` 字段（可能误伤、需视上下文），请逐条核对：",
            "",
        "| ASR | 修订为 | 触发次数 | 位置与上下文 | 风险说明 |",
        "|---|---|---|---|---|",
        ]
        for rule, cnt, contexts in warnings:
            locations = '<br>'.join(
                f"L{line}:C{column} `{snippet.replace('|', '\\|').replace('`', 'ˋ')}`"
                for line, column, snippet in contexts
            )
            if cnt > len(contexts):
                locations += f"<br>…共 {cnt} 处"
            lines.append(
                f"| `{rule['from']}` | `{rule['to']}` | {cnt} | {locations} | {rule['warning']} |"
            )

    lines += [
        "",
        "## 三、修订后建议人工复核的语境",
        "",
        "- 经文引用段落（《金刚经》/《华严经》/《楞严经》/《六祖坛经》/《心王铭》）按原典字字回填",
        "- 史实细节（朝代、年号、人物关系）核对",
        "- 同音异字（如本心/本性、自心/自性）按讲者用语统一",
        "- 标点：ASR 通常不会自动加问号、引号、冒号，需人工补充",
        "",
    ]
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2 or '-h' in sys.argv or '--help' in sys.argv:
        print(__doc__)
        sys.exit(0)

    requested_input_path = sys.argv[1]
    input_path, used_fallback = resolve_input_path(requested_input_path)
    report_only = '--report' in sys.argv

    if not os.path.exists(input_path):
        print(f"✗ 找不到输入文件：{requested_input_path}", file=sys.stderr)
        sys.exit(1)
    if used_fallback:
        print(f"↪ 输入文件不存在，已自动改用：{input_path}")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    dict_path = os.path.join(script_dir, '宁波口音佛教讲经_ASR词典.json')
    if not os.path.exists(dict_path):
        print(f"✗ 找不到词典：{dict_path}", file=sys.stderr)
        sys.exit(1)

    # 读取
    with open(input_path, 'r', encoding='utf-8') as f:
        original = f.read()
    input_digest, duplicate_inputs = audit_input_identity(input_path)
    try:
        dictionary = load_dict(dict_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"✗ 词典校验失败：{exc}", file=sys.stderr)
        sys.exit(1)

    print(f"→ 词典版本：{dictionary['meta']['version']}（{dictionary['meta']['date']}）")
    print(f"→ 词典条数：{dictionary['meta']['total_entries']}")
    print(f"→ 输入文件：{input_path}  ({len(original)} 字)")
    print(f"→ 输入 SHA-256：{input_digest}")
    if duplicate_inputs:
        print("⚠️  输入与其他讲次逐字相同：")
        for duplicate in duplicate_inputs:
            print(f"   - {duplicate}")
    print(f"→ 开始替换...\n")

    # 应用
    revised, stats, warnings, sorted_rules = apply_rules(original, dictionary['rules'])

    # 报告
    report = make_report(
        stats,
        sorted_rules,
        warnings,
        len(original),
        dictionary.get('meta'),
        {'sha256': input_digest, 'duplicates': duplicate_inputs},
    )

    # 输出
    base, _ = os.path.splitext(input_path)
    report_path = base + '_校对报告.md'
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)
    print(f"✓ 校对报告：{report_path}")

    if not report_only:
        if len(sys.argv) >= 3 and not sys.argv[2].startswith('--'):
            output_path = sys.argv[2]
        else:
            output_path = base + '_修订版.txt'
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(revised)
        print(f"✓ 修订文本：{output_path}")
        print(f"\n总替换：{sum(stats.values())} 次")
        print(f"触发规则：{len(stats)} 条")
        if warnings:
            print(f"⚠️  高风险触发：{len(warnings)} 条，请查阅报告人工复核")
    else:
        print(f"\n（仅生成报告模式）总替换：{sum(stats.values())} 次")


if __name__ == '__main__':
    main()

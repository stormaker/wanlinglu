#!/usr/bin/env python3
"""
宁波口音佛教讲经 ASR 自动校对工具 v1.18

用法：
    python3 asr_proofread.py <input.txt> [output.txt]
    python3 asr_proofread.py <input.txt> --report   # 仅生成校对报告，不修改
    python3 asr_proofread.py <input.txt> [output.txt] --report-path <报告.md>
    python3 asr_proofread.py <input.txt> [output.txt] --overwrite-report

    python3 asr_proofread.py <input.txt> [output.txt] --dict-path <历史词典.json>
    python3 asr_proofread.py <input.md> [output.txt] --new-lecture

报告位置（v1.8 起）：
    默认写到输入同目录的 <输入名>_校对报告.md。若该文件已存在（已交付讲次
    重跑），不覆盖，改写到 <输入名>_校对报告_v<词典版本>.md；
    --overwrite-report 显式覆盖，--report-path 指定任意路径。

依赖：
    宁波口音佛教讲经_ASR词典.json （需与本脚本在同一目录）

工作流：
    Step 1: 按 priority 从高到低，逐条全局替换
    Step 2: 输出修订版 + 校对报告（哪些规则触发、各触发几次）
    Step 3: 高风险规则（带 warning 字段）单独列出，提示人工复核

规则类型：
    context_anchored=True 且 from==to 的规则是「保护规则」：它不改字，只把
    已知误伤语境锁住，阻止同优先级及更低优先级的裸规则改写该片段。
    可选 audit 字段 {help, harm, unknown} 记录裸规则在历史人工稿上的逐处
    精度（由 04 分析与处理/_rule_audit.py 生成），报告中展示供复核参考。

v1.10 报告列出所有实际触发的非锚定规则及原始 ASR 位置，即使未标 warning，
也需逐条复核；原始出现次数与实际替换次数分别展示，避免混淆级联命中。

v1.18 输入身份审计识别句级时间轴 TXT，检查不同讲次的同文稿。
v1.17 新讲首跑可用 --new-lecture，要求显式输入路径存在，并拒绝训练稿及跨讲重复稿。
v1.16 按输入哈希展示实际匹配训练讲次及人工稿哈希；新讲报告不再误称本讲为训练拟合。
v1.15 报告列出历讲上下文规则命中来源，避免混淆训练拟合与新讲泛化。
v1.14 可选 meta.feedback_training_history 记录各回流讲次的训练输入哈希；
输入 ASR 命中任一讲时报告为该讲训练集复跑，不再只比对最近一讲。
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
    feedback = dictionary['meta'].get('feedback_training')
    history = dictionary['meta'].get('feedback_training_history')
    if history is not None and not isinstance(history, list):
        raise ValueError('feedback_training_history 必须是数组')
    for name, item in ([('feedback_training', feedback)] if feedback is not None else []) + \
            [('feedback_training_history', item) for item in history or []]:
        if (not isinstance(item, dict)
                or type(item.get('lecture')) is not int
                or item['lecture'] < 1
                or any(not isinstance(item.get(key), str)
                       or not re.fullmatch(r'[0-9a-f]{64}', item[key])
                       for key in ('asr_sha256', 'gold_sha256', 'decisions_sha256'))):
            raise ValueError(f'{name} 必须包含讲次及完整训练输入 SHA-256')
        for key in ('diff_sha256', 'baseline_sha256'):
            if key in item and (not isinstance(item[key], str)
                    or not re.fullmatch(r'[0-9a-f]{64}', item[key])):
                raise ValueError(f'{name} {key} 必须是完整 SHA-256')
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
        if 'audit' in rule:
            audit = rule['audit']
            if not isinstance(audit, dict) or any(
                not isinstance(audit.get(key), int) or audit[key] < 0
                for key in ('help', 'harm', 'unknown')
            ):
                raise ValueError(
                    f"词典第 {index + 1} 条 audit 必须含非负整数 help/harm/unknown"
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


ASR_LECTURE_STEM = re.compile(r'_(\d+)_语音稿(?:_时间轴)?$')


def audit_input_identity(input_path, *, payload=None):
    """计算输入 SHA-256，并查找同目录中其他讲次的逐字重复稿。

    同一讲次的 .txt/.md 双格式存档不视为误用；不同讲次之间
    哈希相同时返回预警清单，供新讲首跑前核对。
    """
    current = Path(input_path)
    if payload is None:
        payload = current.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    lecture_match = ASR_LECTURE_STEM.search(current.stem)
    lecture = lecture_match.group(1) if lecture_match else None
    duplicates = []
    for candidate in sorted(current.parent.glob('*_语音稿*.*')):
        if (candidate == current or candidate.suffix.lower() not in {'.txt', '.md'}
                or not candidate.is_file()):
            continue
        candidate_match = ASR_LECTURE_STEM.search(candidate.stem)
        if not candidate_match and not candidate.stem.endswith('_语音稿'):
            continue
        if candidate_match and candidate_match.group(1) == lecture:
            continue
        if hashlib.sha256(candidate.read_bytes()).hexdigest() == digest:
            duplicates.append(str(candidate))
    return digest, duplicates


def matching_feedback(dict_meta, digest):
    feedback = dict_meta.get('feedback_training')
    history = dict_meta.get('feedback_training_history') or []
    return [item for item in ([feedback] if feedback else []) + history
            if digest and item['asr_sha256'] == digest]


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


def is_guard_rule(rule):
    """上下文锚定且 from==to：只锁定语境、不改字的保护规则。"""
    return bool(rule.get('context_anchored')) and rule['from'] == rule['to']


def is_usable_rule(rule):
    return not rule.get('_') and (rule['from'] != rule['to'] or is_guard_rule(rule))


def audit_label(rule):
    """把历史逐处精度渲染成报告文本；无审计数据返回 '-'。"""
    audit = rule.get('audit')
    if not audit:
        return '-'
    judged = audit['help'] + audit['harm']
    if not judged:
        return f"未判定 {audit['unknown']}"
    precision = audit['help'] / judged * 100
    label = f"{audit['help']}✓/{audit['harm']}✗（{precision:.0f}%）"
    return ('⚠️ ' + label) if audit['harm'] >= audit['help'] else label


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
        if not is_usable_rule(rule):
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


def _markdown_table_cell(value):
    """Escape rule text before embedding it in a Markdown table cell."""
    return re.sub(r'\s+', ' ', str(value)).strip().replace('|', '\\|').replace('`', 'ˋ')


def resolve_report_path(input_path, dict_version, explicit=None, overwrite=False):
    """决定报告写入位置：显式路径优先；默认路径已存在且未要求覆盖时，
    改写到带词典版本号的旁路文件，避免覆盖已交付报告。"""
    if explicit:
        return explicit
    base, _ = os.path.splitext(input_path)
    default = base + '_校对报告.md'
    if overwrite or not os.path.exists(default):
        return default
    return f"{base}_校对报告_v{dict_version}.md"


def parse_cli(argv):
    """解析 argv[1:]：返回 (输入, 输出或 None, 选项 dict)。"""
    positional, options = [], {
        'report': False, 'report_path': None, 'overwrite_report': False,
        'dict_path': None, 'new_lecture': False,
    }
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == '--report':
            options['report'] = True
        elif arg == '--overwrite-report':
            options['overwrite_report'] = True
        elif arg == '--new-lecture':
            options['new_lecture'] = True
        elif arg in {'--report-path', '--dict-path'}:
            if index + 1 >= len(argv) or argv[index + 1].startswith('--'):
                raise ValueError(f'{arg} 需要一个路径参数')
            index += 1
            options['report_path' if arg == '--report-path' else 'dict_path'] = argv[index]
        elif arg.startswith('--'):
            raise ValueError(f'未知选项：{arg}')
        else:
            positional.append(arg)
        index += 1
    if not positional or len(positional) > 2:
        raise ValueError('需要 1 个输入路径和可选的 1 个输出路径')
    output = positional[1] if len(positional) == 2 else None
    return positional[0], output, options


def make_report(
    stats, sorted_rules, warnings, total_chars, dict_meta=None, input_meta=None
):
    """生成 Markdown 校对报告"""
    dict_meta = dict_meta or {}
    input_meta = input_meta or {}
    anchored_rule_hits = sum(
        1 for index, rule in sorted_rules
        if index in stats and rule.get('context_anchored')
    )
    anchored_replacements = sum(
        stats[index] for index, rule in sorted_rules
        if index in stats and rule.get('context_anchored')
    )
    warning_rule_hits = len(warnings)
    warning_replacements = sum(count for _, count, _ in warnings)
    unanchored_warning_hits = sum(
        1 for rule, _, _ in warnings if not rule.get('context_anchored')
    )
    unanchored_warning_replacements = sum(
        count for rule, count, _ in warnings if not rule.get('context_anchored')
    )
    guard_hits = sum(
        stats[index] for index, rule in sorted_rules
        if index in stats and is_guard_rule(rule)
    )
    audited_harm_rules = [
        (rule, count) for rule, count, _ in warnings
        if rule.get('audit') and rule['audit']['harm'] > 0
    ]
    lines = [
        "# ASR 校对报告",
        "",
        f"- 词典版本：v{dict_meta.get('version', 'unknown')}（{dict_meta.get('date', 'unknown')}）",
        f"- 总字数：{total_chars}",
        f"- 输入 SHA-256：`{input_meta.get('sha256', 'unknown')}`",
        f"- 触发规则数：{len(stats)} / "
        f"{sum(1 for _, r in sorted_rules if is_usable_rule(r))} "
        "条可用规则",
        f"- 总替换次数：{sum(stats.values())}",
        f"- 上下文锚定触发：{anchored_rule_hits} 条 / "
        f"{anchored_replacements} 次",
        f"- 高风险触发：{warning_rule_hits} 条 / {warning_replacements} 次；"
        f"其中非锚定裸规则 {unanchored_warning_hits} 条 / "
        f"{unanchored_warning_replacements} 次",
        f"- 保护规则锁定误伤语境：{guard_hits} 处",
        f"- 高风险中有历史误伤记录：{len(audited_harm_rules)} 条 / "
        f"{sum(count for _, count in audited_harm_rules)} 次",
        "",
    ]
    # 训练讲的整句锚定命中不能当作新讲词汇泛化能力。
    learned_hits = [(rule, stats[index]) for index, rule in sorted_rules
                    if index in stats and rule.get('context_anchored')
                    and rule.get('source_lecture')]
    if learned_hits:
        lines.append('- 历讲上下文规则命中来源：' + '、'.join(
            f'L{lecture}（{sum(count for rule, count in learned_hits if rule["source_lecture"] == lecture)} 次）'
            for lecture in sorted({rule['source_lecture'] for rule, _ in learned_hits})) +
            '。这些命中不代表新讲泛化准确率。')
        lines.append('')
    feedback = dict_meta.get('feedback_training')
    if feedback:
        digest = input_meta.get('sha256')
        matched = matching_feedback(dict_meta, digest)
        if digest:
            trained = sorted({item['lecture'] for item in matched})
            if digest == feedback['asr_sha256']:
                relation = '与最近回流的训练ASR相同，属于训练集复跑'
            elif trained:
                relation = f'与 L{trained[0]} 回流的训练ASR相同，属于训练集复跑'
            else:
                relation = '与最近回流的训练ASR不同，需独立原典与听音核对'
            lines.append(f'- 当前输入关系：{relation}。')
        if matched:
            for lecture, gold_hash in sorted({(item['lecture'], item['gold_sha256'])
                                              for item in matched}):
                lines.append(f'- 匹配训练真值：L{lecture}；人工稿 SHA-256：`{gold_hash}`。')
            lines.append('- 本输入为训练集复跑；与上述人工稿比较的相似度属于训练拟合。')
        lines += [
            f"- 最近人工反馈来源：L{feedback['lecture']}；该讲回归相似度属于训练拟合，不能推定新讲准确率。",
            f"- 最近反馈人工稿 SHA-256：`{feedback['gold_sha256']}`",
            f"- 审阅决策 SHA-256：`{feedback['decisions_sha256']}`",
            "",
        ]
        for key, label in [('diff_sha256', '训练差分'), ('baseline_sha256', '回流前词典')]:
            if key in feedback:
                lines.append(f"- {label} SHA-256：`{feedback[key]}`")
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
        "| 优先级 | 类别 | ASR | 修订为 | 次数 | 来源讲次 | 学习版本 |",
        "|---|---|---|---|---|---|---|",
    ]
    for idx, rule in sorted_rules:
        if idx in stats:
            source_lecture = (
                f"L{rule['source_lecture']}" if rule.get('source_lecture') else '-'
            )
            learned_version = (
                f"v{rule['learned_version']}" if rule.get('learned_version') else '-'
            )
            category = _markdown_table_cell(rule['category'])
            source = _markdown_table_cell(rule['from'])
            target = _markdown_table_cell(rule['to'])
            lines.append(
                f"| P{rule['priority']} | {category} | `{source}` | "
                f"`{target}` | {stats[idx]} | "
                f"{source_lecture} | {learned_version} |"
            )

    if warnings:
        lines += [
            "",
            "## 二、⚠️ 高风险规则触发（需人工复核）",
            "",
            "以下规则带有 `warning` 字段（可能误伤、需视上下文），请逐条核对：",
            "",
        "| ASR | 修订为 | 触发次数 | 历史精度 | 位置与上下文 | 风险说明 |",
        "|---|---|---|---|---|---|",
        ]
        for rule, cnt, contexts in warnings:
            locations = '<br>'.join(
                f"L{line}:C{column} `{snippet.replace('|', '\\|').replace('`', 'ˋ')}`"
                for line, column, snippet in contexts
            )
            if cnt > len(contexts):
                locations += f"<br>…共 {cnt} 处"
            source = _markdown_table_cell(rule['from'])
            target = _markdown_table_cell(rule['to'])
            warning = _markdown_table_cell(rule['warning'])
            lines.append(
                f"| `{source}` | `{target}` | {cnt} | {audit_label(rule)} | "
                f"{locations} | {warning} |"
            )

    original = input_meta.get('original')
    if original is not None:
        lines += [
            '',
            '## 非锚定规则原始语境复核（含未标 warning 的规则）',
            '',
            '仅列实际触发的非锚定规则；原文出现次数不等于实际替换次数。'
            '原文语境用于核对字义，不表示每处均被替换；无原文命中提示可能的级联替换。',
            '',
            '| ASR | 修订为 | 实际替换 | 原文出现 | 原始位置与上下文 |',
            '|---|---|---|---|---|',
        ]
        for idx, rule in sorted_rules:
            if idx not in stats or rule.get('context_anchored'):
                continue
            contexts = find_occurrence_contexts(original, rule['from'])
            locations = '<br>'.join(
                f'L{line}:C{column} `{_markdown_table_cell(snippet)}`'
                for line, column, snippet in contexts
            ) or '原文无字面命中；请核查前序规则造成的级联替换'
            original_count = original.count(rule['from'])
            if original_count > len(contexts):
                locations += f'<br>…原文共 {original_count} 处，展示前 {len(contexts)} 处'
            lines.append(
                f"| `{_markdown_table_cell(rule['from'])}` | "
                f"`{_markdown_table_cell(rule['to'])}` | {stats[idx]} | "
                f'{original_count} | {locations} |'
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

    try:
        requested_input_path, output_arg, options = parse_cli(sys.argv[1:])
    except ValueError as exc:
        print(f"✗ 参数错误：{exc}", file=sys.stderr)
        sys.exit(2)
    input_path, used_fallback = requested_input_path, False
    if not options['new_lecture']:
        input_path, used_fallback = resolve_input_path(requested_input_path)
    report_only = options['report']

    if not os.path.exists(input_path):
        print(f"✗ 找不到输入文件：{requested_input_path}", file=sys.stderr)
        sys.exit(1)
    if used_fallback:
        print(f"↪ 输入文件不存在，已自动改用：{input_path}")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    dict_path = options['dict_path'] or os.path.join(
        script_dir, '宁波口音佛教讲经_ASR词典.json'
    )
    if not os.path.exists(dict_path):
        print(f"✗ 找不到词典：{dict_path}", file=sys.stderr)
        sys.exit(1)

    try:
        payload = Path(input_path).read_bytes()
        original = payload.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
        input_digest, duplicate_inputs = audit_input_identity(input_path, payload=payload)
    except (OSError, UnicodeError) as exc:
        print(f"✗ 无法读取语音稿：{exc}", file=sys.stderr)
        sys.exit(1)
    try:
        dictionary = load_dict(dict_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"✗ 词典校验失败：{exc}", file=sys.stderr)
        sys.exit(1)

    if options['new_lecture']:
        training = sorted({item['lecture'] for item in
                           matching_feedback(dictionary['meta'], input_digest)})
        if training or duplicate_inputs:
            print(f"✗ 新讲首跑输入重复：{input_path}", file=sys.stderr)
            if training:
                lectures = '、'.join(f'L{number}' for number in training)
                print(f"   命中训练语音稿：{lectures}", file=sys.stderr)
            for duplicate in duplicate_inputs:
                print(f"   同文语音稿：{duplicate}", file=sys.stderr)
            sys.exit(1)

    print(f"→ 词典文件：{Path(dict_path).resolve()}")
    print(f"→ 词典 SHA-256：{hashlib.sha256(Path(dict_path).read_bytes()).hexdigest()}")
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
        {'sha256': input_digest, 'duplicates': duplicate_inputs, 'original': original},
    )

    # 输出
    base, _ = os.path.splitext(input_path)
    report_path = resolve_report_path(
        input_path,
        dictionary['meta']['version'],
        options['report_path'],
        options['overwrite_report'],
    )
    if report_path != base + '_校对报告.md' and not options['report_path']:
        print(f"↪ 已有交付报告，不覆盖；本次报告另存为版本旁路文件")
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)
    print(f"✓ 校对报告：{report_path}")

    if not report_only:
        output_path = output_arg or base + '_修订版.txt'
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

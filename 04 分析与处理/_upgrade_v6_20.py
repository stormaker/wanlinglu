#!/usr/bin/env python3
"""L24 人工精校稿回流 + 裸规则精度强化：v6.19 -> v6.20。

两部分：
  A. L24 差分回流：读 L24_整列差分.tsv，过滤纯增删与顺稿块，学习双侧上下文规则。
  B. 裸规则精度强化：用 _rule_audit.py 的逐处判定（L1-24 人工稿，排除 L19）
     - harm >= help：撤回裸规则，把历史正确/无法判定命中改写为上下文锚定规则
     - help >  harm：保留裸规则（保留对新讲的泛化），为每处误伤语境加保护规则
     - 高风险及有误伤记录的裸规则写入 audit 字段，供 asr_proofread v1.7 报告展示
"""

import csv
import hashlib
import json
import os
import re
import sys
from pathlib import Path


ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
ASR_PATH = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_24_语音稿.md'
GOLD_PATH = ROOT / '03 精校稿' / '黄檗祖师_宛陵录_24_精校稿.md'
TSV_PATH = ROOT / '04 分析与处理' / 'L24_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.19'
EXPECTED_BASE_SHA256 = 'f529d994016a01f699d6ea160be4ba8cb176d8494c392e8e3c4b3cf11d75b223'
EXPECTED_ASR_SHA256 = 'bba9da51280695a64e6fca07ee5dded49a7ee9cef73a688f2f930bd848d5e07d'
EXPECTED_GOLD_SHA256 = '841911181a3e2577cf357059da7383ce5885272aa8cb03b10ed187791616fd3e'
EXPECTED_TSV_SHA256 = '7c2371a19c9d70a75352a899a6936b8255b293662f6a2716e343c157f18a838f'
TARGET_VERSION = '6.20'
TARGET_DATE = '2026-09-28'
SOURCE_LECTURE = 24
# L19 语音稿与 L21 逐字相同（已知输入身份异常），不参与精度审计与跨讲唯一性判定。
AUDIT_SKIP = {19}

# 这些双向块只是在人工稿中压缩口语、调整代词或统一文风，不作为 ASR 错误学习。
RULES_TO_SKIP = {
    '内耗，这样子就永远就落实不了',
    '念头一起的时候，万象就现前。所谓',
    '肚子正饿的时候，想到要吃',
    '够想到的，能够看到的，能够争论的那',
    '也是这样，说，他就如同虚空',
    '们有任何的用头脑意识所分析的这个地方，也没',
    '祖师他所讲的虚空它是什么样子的？它是无边',
    '本来如此。他的这个样',
    '有，有中间也没有，他从来就是这样子。他不是因为',
    '去分析了他他就有实际的内与外了。我们的法',
    '人本有的那个心性，他就与虚空是一样，没有',
    '所谓的悟。他就是我们悟到了，他本来就是',
    '子，这条蛇。它从来就没有存在过。我们也不能够说这条原来这条',
    '灭了，只能够说这条蛇它本来就没',
    '其实。妄念它本来就是空，它本来就没',
}

# C. 跨讲通用音变：ASR 形在 L1-24 人工稿中从未以原形出现，且在 ≥2 讲 ASR 复现或为
#    固定专名/经文术语。合法常用词（空调/毅力/名校/姻缘）带 warning，首跑须复核。
EXTRA_RULES = [
    ('涅盘', '涅槃', 85, '经文整句', None),
    ('中盟', '宗门', 70, '公案专名', None),
    ('建信', '见性', 70, '心性见知', None),
    ('主是他', '祖师他', 70, '公案专名', None),
    ('谜与雾', '迷与悟', 85, '心性见知', None),
    ('迷与物', '迷与悟', 85, '心性见知', None),
    ('三层教', '三乘教', 70, '经文整句', None),
    ('妙友', '妙有', 70, '心性见知', None),
    ('法性之耳', '法性自尔', 85, '经文整句', None),
    ('六叔大师', '六祖大师', 85, '公案专名', None),
    ('六苏大师', '六祖大师', 85, '公案专名', None),
    ('六主大师', '六祖大师', 85, '公案专名', None),
    ('三河大地', '山河大地', 85, '经文整句', None),
    ('三个大地', '山河大地', 85, '经文整句', None),
    ('释放世界', '十方世界', 85, '经文整句', None),
    ('日用万兴', '日用万行', 85, '经文整句', None),
    ('事件出事件', '世间出世间', 85, '经文整句', None),
    ('空调', '空掉', 60, '其他', '空调本身是合法词，讲“空掉执着”时才改'),
    ('毅力', '义理', 60, '心性见知', '毅力本身是合法词，讲“佛法义理”时才改'),
    ('名校', '名相', 60, '心性见知', '名校本身是合法词，讲“名相/假名”时才改'),
    ('姻缘', '因缘', 60, '心性见知', '姻缘本身是合法词，讲“因缘所生”时才改'),
]

PUNCT_OR_SPACE = re.compile(r'[\s。，、；：？！“”‘’「」『』（）()【】《》〈〉—…·"\'\.]')
MARKER_BASE = 0xF0000
MAX_WINDOW = 12

sys.path.insert(0, str(ROOT / '处理脚本和语料'))
sys.path.insert(0, str(ROOT / '04 分析与处理'))
from asr_proofread import apply_rules, is_usable_rule, validate_dict  # noqa: E402
from _residual import load_pair, normalize, residual_pairs, is_hc  # noqa: E402
from _rule_audit import CONTEXT_WIDTHS, audit, available_lectures  # noqa: E402


def sha256_of(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_training_inputs():
    expected = {
        ASR_PATH: EXPECTED_ASR_SHA256,
        GOLD_PATH: EXPECTED_GOLD_SHA256,
        TSV_PATH: EXPECTED_TSV_SHA256,
    }
    for path, digest in expected.items():
        if not path.exists() or sha256_of(path) != digest:
            raise ValueError(f'训练输入已变更或缺失：{path}')


def priority_of(source):
    source_length = len(PUNCT_OR_SPACE.sub('', source))
    if source_length >= 12:
        return 100
    if source_length >= 6:
        return 90
    if source_length >= 2:
        return 85
    return 80


def classify(source, target):
    text = source + target
    if any(word in text for word in (
        '黄檗', '断际', '宛陵录', '祖师', '六祖', '圆觉经', '禅宗', '宗门',
    )):
        return '公案专名'
    if any(word in text for word in (
        '自性', '本心', '佛性', '法性', '真如', '妄想', '见性', '凡圣', '迷悟',
        '寂灭', '妙有', '真空',
    )):
        return '心性见知'
    if priority_of(source) >= 90:
        return '经文整句'
    return '其他'


def load_candidates():
    candidates = []
    skipped_insert_delete = 0
    skipped_editorial = 0
    long_context_rules = 0
    seen = {}
    with TSV_PATH.open(encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle, delimiter='\t')
        expected_fields = {
            'len_a', 'len_g', 'anchored_from_clean', 'from_raw', 'to_punct', 'ctx'
        }
        if set(reader.fieldnames or ()) != expected_fields:
            raise ValueError(f'差分文件表头异常：{TSV_PATH}')
        for line_number, row in enumerate(reader, start=2):
            source = row['from_raw']
            target = row['to_punct']
            if int(row['len_a']) == 0 or int(row['len_g']) == 0:
                skipped_insert_delete += 1
                continue
            if not source or not target or source == target:
                continue
            if source in RULES_TO_SKIP:
                skipped_editorial += 1
                continue
            if source in seen:
                raise ValueError(
                    f'候选 from 重复：{source!r}（第 {seen[source]}/{line_number} 行）'
                )
            seen[source] = line_number
            if len(source) > 20:
                long_context_rules += 1
            candidates.append({
                'from': source,
                'to': target,
                'priority': priority_of(source),
                'category': classify(source, target),
                'context_anchored': True,
                'source_lecture': SOURCE_LECTURE,
                'learned_version': TARGET_VERSION,
            })
    if skipped_editorial != len(RULES_TO_SKIP):
        raise ValueError('文风排除清单未完整命中 L24 差分')
    return candidates, skipped_insert_delete, skipped_editorial, long_context_rules


def asr_texts():
    return {n: load_pair(n)[0] for n in available_lectures()}


def assert_candidate_scope(candidates, transcripts):
    asr = transcripts[SOURCE_LECTURE]
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        raise ValueError(f'{len(unresolved)} 条候选无法 literal 命中 L24 ASR')
    cross_hits = [
        (n, rule['from']) for n, text in transcripts.items() if n != SOURCE_LECTURE
        for rule in candidates if rule['from'] in text
    ]
    if cross_hits:
        raise ValueError(f'L24 候选意外命中旧讲：{cross_hits[:3]}')


def load_base_dictionary():
    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    version = dictionary.get('meta', {}).get('version')
    backup_path = DICT_PATH.with_suffix('.v6.19.bak.json')
    if version == TARGET_VERSION:
        if not backup_path.exists() or sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('v6.20 重训需要完整且哈希匹配的 v6.19 备份')
        dictionary = json.loads(backup_path.read_text(encoding='utf-8'))
    elif version == EXPECTED_BASE_VERSION:
        if sha256_of(DICT_PATH) != EXPECTED_BASE_SHA256:
            raise ValueError('当前 v6.19 基线 SHA-256 异常，拒绝升级')
        if backup_path.exists() and sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('已有 v6.19 备份哈希异常，拒绝覆盖')
    else:
        raise ValueError(f'升级基线必须是 v{EXPECTED_BASE_VERSION}，当前是 v{version}')
    return dictionary, backup_path


def write_json_atomically(path, data):
    temp_path = path.with_name(path.name + '.tmp')
    temp_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    os.replace(temp_path, path)


# ---------- B. 裸规则精度强化 ----------

def snapshot_before(text, rules, target_index, group_start=False):
    """复现 apply_rules 的执行顺序，返回目标规则执行前的文本与占位表。

    group_start=True 时返回目标规则所在优先级组开始前的文本：新锚定规则与
    目标同优先级，会先于该组全部裸规则执行，窗口必须在组起点就已存在。
    """
    target_priority = rules[target_index]['priority']
    protected = []
    for index, rule in execution_order(rules):
        if index == target_index or (
            group_start and rule['priority'] == target_priority
        ):
            return text, protected
        text = apply_one(text, rule, protected)
    raise ValueError(f'规则 {target_index} 不在执行序列中')


def execution_order(rules):
    """与 asr_proofread.apply_rules 完全一致的执行顺序。"""
    return sorted(
        enumerate(rules),
        key=lambda x: (
            -x[1]['priority'],
            -int(x[1].get('context_anchored', False)),
            -len(x[1]['from']) if x[1].get('context_anchored', False) else 0,
        ),
    )


def apply_one(text, rule, protected):
    if not is_usable_rule(rule) or rule['from'] not in text:
        return text
    if rule.get('context_anchored'):
        marker = chr(MARKER_BASE + len(protected))
        protected.append((marker, rule['to']))
        return text.replace(rule['from'], marker)
    return text.replace(rule['from'], rule['to'])


def finish_from(text, protected, rules, target_index, skip_target=False):
    """从目标规则（含）起跑完剩余规则并恢复占位，返回最终文本。"""
    protected = list(protected)
    started = False
    for index, rule in execution_order(rules):
        if index == target_index:
            started = True
            if skip_target:
                continue
        if started:
            text = apply_one(text, rule, protected)
    return restore(text, protected)


SENTINEL_OPEN, SENTINEL_CLOSE, BREAK = '\ue000', '\ue001', '\ue003'


def window_final_output(snapshot, protected, rules, index, start, end, old_final,
                        skip_target):
    """用哨兵圈住窗口跑完剩余规则：返回窗口最终文本；若窗口外结果与旧版
    不一致（说明有规则跨越窗口边界），返回 None。

    skip_target=True（保护模式）时窗口内不执行目标裸规则，其余规则照常。
    """
    inner = snapshot[start:end]
    if skip_target:
        source = rules[index]['from']
        if len(source) < 2:
            return None
        # 在误伤命中字间插入断字符，模拟保护：目标裸规则无法在窗口内匹配。
        inner = inner.replace(source, BREAK.join(source))
    marked = snapshot[:start] + SENTINEL_OPEN + inner + SENTINEL_CLOSE + snapshot[end:]
    final = finish_from(marked, protected, rules, index)
    if final.count(SENTINEL_OPEN) != 1 or final.count(SENTINEL_CLOSE) != 1:
        return None
    head, rest = final.split(SENTINEL_OPEN)
    body, tail = rest.split(SENTINEL_CLOSE)
    if not old_final.startswith(head) or not old_final.endswith(tail):
        return None
    if len(head) + len(tail) > len(old_final):
        return None
    body = body.replace(BREAK, '')
    # 撤回模式要求旧讲输出逐字不变；保护模式只允许窗口内撤销误伤。
    if not skip_target and head + body + tail != old_final:
        return None
    return body


def snapshot_before_final(text, rules):
    """整讲在当前规则集下的最终输出（与 apply_rules 等价）。"""
    return apply_rules(text, rules)[0]


def restore(text, protected):
    for marker, target in protected:
        text = text.replace(marker, target)
    return text


def occurrence_verdict(snapshot, protected, position, source, target, gold):
    left_all = normalize(restore(snapshot[:position], protected))
    right_all = normalize(restore(snapshot[position + len(source):], protected))
    source_n, target_n = normalize(source), normalize(target)
    for width in CONTEXT_WIDTHS:
        left = left_all[-width:]
        right = right_all[:width]
        good = (left + target_n + right) in gold
        bad = (left + source_n + right) in gold
        if good != bad:
            return 'help' if good else 'harm'
    return 'unknown'


def pick_window(snapshot, position, length, lecture, transcripts, taken, start_text,
                spans, occurrences, wanted, finalize):
    """在执行前快照中取最短的唯一上下文窗口（须字面存在于原始 ASR）。

    spans 记录本讲已占用的原始 ASR 区间：锚定规则以占位符保护输出，
    窗口一旦重叠，先执行的规则会吞掉后者的上下文。相邻命中（如「本性，本性」）
    可以并入同一窗口，但窗口内每处命中都必须属于本轮要落地的判定类别。
    返回 (window, window_start, 覆盖的命中位置列表)。
    """
    for total in range(2, 2 * MAX_WINDOW + 1):
        for left in range(min(total, MAX_WINDOW), -1, -1):
            right = total - left
            if right > MAX_WINDOW or position - left < 0:
                continue
            window_start = position - left
            window_end = position + length + right
            window = snapshot[window_start:window_end]
            if len(window) < length + left + right:
                continue
            covered, straddled = [], False
            for other, verdict in occurrences.items():
                if window_start <= other and other + length <= window_end:
                    if verdict not in wanted:
                        straddled = True
                    covered.append(other)
                elif other < window_end and window_start < other + length:
                    straddled = True
            if straddled:
                continue
            if '\n' in window or any(ord(ch) >= MARKER_BASE for ch in window):
                continue
            if snapshot.count(window) != 1 or start_text.count(window) != 1:
                continue
            if window in taken:
                continue
            if transcripts[lecture].count(window) != 1:
                continue
            raw_start = transcripts[lecture].find(window)
            raw_end = raw_start + len(window)
            if any(raw_start < end and start < raw_end
                   for start, end in spans.get(lecture, ())):
                continue
            if any(window in text for n, text in transcripts.items()
                   if n != lecture and n not in AUDIT_SKIP):
                continue
            target = finalize(window_start, window_end)
            if target is None:
                continue
            spans.setdefault(lecture, []).append((raw_start, raw_end))
            return window, target, sorted(covered)
    return None, None, []


def harden_bare_rules(rules, audit_results, transcripts):
    golds = {n: normalize(load_pair(n)[1]) for n in transcripts if n not in AUDIT_SKIP}
    taken = {rule['from'] for rule in rules}
    retract, guarded, new_rules, unplaced = [], [], [], []
    spans = {}
    for result in audit_results:
        if result['harm'] == 0:
            continue
        index, rule = result['index'], result['rule']
        source, length = rule['from'], len(rule['from'])
        mode = 'retract' if result['harm'] >= result['help'] else 'guard'
        # 撤回时只放掉确证误伤处；正确与无法判定处都锚定保留，旧讲行为不变。
        wanted = {'help', 'unknown'} if mode == 'retract' else {'harm'}
        for lecture in sorted(result['per_lecture']):
            snapshot, protected = snapshot_before(transcripts[lecture], rules, index)
            start_text, _ = snapshot_before(
                transcripts[lecture], rules, index, group_start=True
            )
            occurrences = {}
            cursor = 0
            while True:
                position = snapshot.find(source, cursor)
                if position < 0:
                    break
                cursor = position + max(1, length)
                occurrences[position] = occurrence_verdict(
                    snapshot, protected, position, source, rule['to'], golds[lecture],
                )
            old_final = restore(
                snapshot_before_final(transcripts[lecture], rules), []
            )

            def finalize(start, end, snapshot=snapshot, protected=protected,
                         old_final=old_final):
                return window_final_output(
                    snapshot, protected, rules, index, start, end, old_final,
                    skip_target=(mode == 'guard'),
                )

            placed = set()
            for position, verdict in sorted(occurrences.items()):
                if verdict not in wanted or position in placed:
                    continue
                window, target, covered = pick_window(
                    snapshot, position, length, lecture, transcripts, taken,
                    start_text, spans, occurrences, wanted, finalize,
                )
                if window is None:
                    unplaced.append((mode, source, lecture, verdict))
                    continue
                placed.update(covered)
                taken.add(window)
                category = rule['category'] if mode == 'retract' else '保护规则'
                new_rules.append({
                    'from': window,
                    'to': target,
                    'priority': rule['priority'],
                    'category': category,
                    'context_anchored': True,
                    'source_lecture': lecture,
                    'learned_version': TARGET_VERSION,
                    'origin_rule': source,
                })
        (retract if mode == 'retract' else guarded).append(result)
    return retract, guarded, new_rules, unplaced


def attach_audit(rules, audit_results):
    by_source = {r['rule']['from']: r for r in audit_results}
    attached = 0
    for rule in rules:
        result = by_source.get(rule['from'])
        if result is None or rule.get('context_anchored'):
            continue
        if rule.get('warning') or result['harm'] > 0:
            rule['audit'] = {
                'help': result['help'],
                'harm': result['harm'],
                'unknown': result['unknown'],
                'lectures': 'L1-24（排除 L19）',
                'version': TARGET_VERSION,
            }
            attached += 1
    return attached


# ---------- 回归门禁 ----------

def metrics(rules, lectures):
    table = {}
    for n in lectures:
        asr, gold = load_pair(n)
        ratio, blocks, subs, pairs, _, _ = residual_pairs(asr, gold, rules)
        high = sum(1 for a, g, _ in pairs if is_hc(a, g))
        table[n] = (ratio, blocks, high, subs)
    return table


def assert_new_rules_fire(rules, new_rules, transcripts):
    by_lecture = {}
    for rule in new_rules:
        by_lecture.setdefault(rule['source_lecture'], set()).add(rule['from'])
    index_of = {rule['from']: i for i, rule in enumerate(rules)}
    silent = []
    for lecture, sources in by_lecture.items():
        _, stats, _, _ = apply_rules(transcripts[lecture], rules)
        silent += [(lecture, s) for s in sources if index_of[s] not in stats]
    if silent:
        raise ValueError(f'{len(silent)} 条新规则未触发：{silent[:5]}')


def main():
    verify_training_inputs()
    dictionary, backup_path = load_base_dictionary()
    validate_dict(dictionary)
    base_rules = dictionary['rules']
    if any(rule.get('learned_version') == TARGET_VERSION for rule in base_rules):
        raise ValueError('v6.19 基线已含 v6.20 规则，拒绝重复叠加')
    transcripts = asr_texts()
    lectures = sorted(transcripts)

    # A. L24 差分回流
    candidates, skipped_empty, skipped_editorial, long_rules = load_candidates()
    assert_candidate_scope(candidates, transcripts)
    existing = {rule['from']: rule for rule in base_rules}
    conflicts = [r for r in candidates
                 if r['from'] in existing and existing[r['from']]['to'] != r['to']]
    if conflicts:
        raise ValueError(f'{len(conflicts)} 条新规则与 v6.19 词典目标冲突')
    l24_rules = [r for r in candidates if r['from'] not in existing]
    rules = base_rules + l24_rules

    # B. 以 L24 回流后的词典审计裸规则
    audit_lectures = [n for n in lectures if n not in AUDIT_SKIP]
    audit_results = audit(rules, audit_lectures)
    retract, guarded, hardening_rules, unplaced = harden_bare_rules(
        rules, audit_results, transcripts
    )
    fatal = [item for item in unplaced if item[3] != 'unknown']
    if fatal:
        raise ValueError(f'{len(fatal)} 处无法取得唯一上下文窗口：{fatal[:5]}')
    retract_sources = {r['rule']['from'] for r in retract}
    rules = [r for r in rules if r['from'] not in retract_sources] + hardening_rules
    # C. 跨讲通用音变（加在最后，逐处审计须零误伤）
    present = {rule['from'] for rule in rules}
    extra_rules = []
    for source, target, priority, category, warning in EXTRA_RULES:
        if source in present:
            raise ValueError(f'通用音变与现有规则重复：{source}')
        rule = {'from': source, 'to': target, 'priority': priority,
                'category': category, 'source_lecture': SOURCE_LECTURE,
                'learned_version': TARGET_VERSION}
        if warning:
            rule['warning'] = warning
        extra_rules.append(rule)
    rules = rules + extra_rules
    extra_audit = [r for r in audit(rules, audit_lectures)
                   if r['rule']['learned_version' if 'learned_version' in r['rule']
                                else 'from'] == TARGET_VERSION
                   and not r['rule'].get('context_anchored')]
    extra_harm = [r for r in extra_audit if r['harm'] > 0]
    if extra_harm:
        raise ValueError('通用音变存在误伤：' + ', '.join(
            f"{r['rule']['from']} {r['help']}✓/{r['harm']}✗" for r in extra_harm))
    attached = attach_audit(rules, audit_results + extra_audit)

    dictionary['rules'] = rules
    meta = dictionary['meta']
    meta['version'] = TARGET_VERSION
    meta['date'] = TARGET_DATE
    meta['source'] = '黄檗祖师《宛陵录》第 1-24 讲 ASR 与人工精校差异归纳'
    meta['total_entries'] = len(rules)
    retract_anchor = sum(1 for r in hardening_rules if r['category'] != '保护规则')
    guard_count = len(hardening_rules) - retract_anchor
    meta['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L24 人工精校稿回流：新增 L24 上下文锚定规则 {len(l24_rules)} 条；'
            f'过滤纯增删 {skipped_empty} 块、顺稿/文风 {skipped_editorial} 块。'
            f'裸规则精度强化（_rule_audit.py，L1-24 排除 L19）：撤回净误伤裸规则 '
            f'{len(retract)} 条并以 {retract_anchor} 条历史正确语境锚定规则替代；'
            f'保留利大于弊裸规则 {len(guarded)} 条并新增保护规则 {guard_count} 条；'
            f'新增跨讲通用音变 {len(extra_rules)} 条（审计零误伤）；'
            f'{attached} 条裸规则写入 audit 精度字段。'
        ),
    })
    validate_dict(dictionary)
    assert_new_rules_fire(rules, l24_rules + hardening_rules, transcripts)

    before = metrics(base_rules, lectures)
    after = metrics(rules, lectures)
    regressions = [
        n for n in lectures if n not in AUDIT_SKIP and n != SOURCE_LECTURE and (
            after[n][0] < before[n][0] - 1e-12 or after[n][1] > before[n][1]
            or after[n][2] > before[n][2]
        )
    ]
    if regressions:
        for n in regressions:
            print(f'  L{n}: {before[n]} -> {after[n]}')
        raise ValueError(f'回归退化：{regressions}')

    if not backup_path.exists():
        backup_path.write_bytes(DICT_PATH.read_bytes())
    if sha256_of(backup_path) != EXPECTED_BASE_SHA256:
        raise ValueError('v6.19 备份写入后 SHA-256 校验失败')
    write_json_atomically(DICT_PATH, dictionary)
    validate_dict(json.loads(DICT_PATH.read_text(encoding='utf-8')))

    print(f'基线：v{EXPECTED_BASE_VERSION} / {len(base_rules)} 条')
    print(f'A. 新增 L24 规则 {len(l24_rules)} 条（纯增删 {skipped_empty}、顺稿 '
          f'{skipped_editorial} 块已过滤；>20 字 {long_rules} 条）')
    print(f'B. 撤回裸规则 {len(retract)} 条 → 锚定替代 {retract_anchor} 条')
    for r in retract:
        print(f'     撤回 {r["rule"]["from"]}→{r["rule"]["to"]}  '
              f'{r["help"]}✓/{r["harm"]}✗/{r["unknown"]}?')
    print(f'   保留+保护裸规则 {len(guarded)} 条 → 保护规则 {guard_count} 条')
    for r in guarded:
        print(f'     保护 {r["rule"]["from"]}→{r["rule"]["to"]}  '
              f'{r["help"]}✓/{r["harm"]}✗/{r["unknown"]}?')
    print(f'C. 跨讲通用音变 {len(extra_rules)} 条')
    for r in sorted(extra_audit, key=lambda r: -r['help']):
        print(f"     {r['rule']['from']}→{r['rule']['to']}  "
              f"{r['help']}✓/{r['harm']}✗/{r['unknown']}?")
    print(f'   写入 audit 字段 {attached} 条')
    for mode, source, lecture, verdict in unplaced:
        print(f'   放行：L{lecture} 的 {source}（{verdict}）无唯一窗口，随裸规则撤回而复原')
    print(f'完成：v{TARGET_VERSION} / {len(rules)} 条；备份：{backup_path}\n')
    print(f"{'讲':>3} | {'v6.19 相似度':>12} | {'v6.20 相似度':>12} | 残差 | 高置信 | 替换")
    for n in lectures:
        b, a = before[n], after[n]
        print(f'{n:>3} | {b[0]*100:>11.6f}% | {a[0]*100:>11.6f}% | '
              f'{b[1]}→{a[1]} | {b[2]}→{a[2]} | {b[3]}→{a[3]}')


if __name__ == '__main__':
    main()

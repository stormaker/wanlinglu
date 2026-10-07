#!/usr/bin/env python3
"""L25 人工精校稿回流 + 裸规则精度复审 + 跨讲通用音变：v6.20 -> v6.21。

两部分：
  A. L25 差分回流：读 L25_整列差分.tsv，过滤纯增删与顺稿块，学习双侧上下文规则。
  B. 裸规则精度强化：用 _rule_audit.py 的逐处判定（L1-25 人工稿，排除 L19）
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
ASR_PATH = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_25_语音稿.md'
GOLD_PATH = ROOT / '03 精校稿' / '黄檗祖师_宛陵录_25_精校稿.md'
TSV_PATH = ROOT / '04 分析与处理' / 'L25_整列差分.tsv'

EXPECTED_BASE_VERSION = '6.20'
EXPECTED_BASE_SHA256 = '0cd02b8e65a20fd86f27c2f3ab23039d92f2babbb3f017b537d62de3d9fb0648'
EXPECTED_ASR_SHA256 = 'ee545850d15bba8120c9c39bfd8d1b8e43ea623e6462fad291f1f2ad299efd41'
EXPECTED_GOLD_SHA256 = '32af9c66343dc38f982584b8d5613a3f4c3deda6d155a787d97c3c885cce95f6'
EXPECTED_TSV_SHA256 = 'e66786c02df70579e26487b7ccea710f557e0666cc7c8bd1d6f62fb7e06e42f9'
TARGET_VERSION = '6.21'
TARGET_DATE = '2026-10-07'
SOURCE_LECTURE = 25
# L19 语音稿与 L21 逐字相同（已知输入身份异常），不参与精度审计与跨讲唯一性判定。
AUDIT_SKIP = {19}

# 这些双向块只是在人工稿中压缩口语、调整代词或统一文风，不作为 ASR 错误学习。
RULES_TO_SKIP = {
    '时也是说得很潇洒，很',
    '的空法。这些菩萨，他们虽然已经',
    '宗的真正的无我，他不是刻意',
    '住我们的一个牢笼',
    '放下执着了，放下执念了',
    '包括释迦牟尼佛，那就是我们',
    '就能够行得出来。就没有丝毫的一丝疑惑',
    '法王，但是却最后做了一个穷',
    '月亮，而不要去抓住这',
}

W_LEGAL = '本身是合法词，仅在讲经语境改写，首跑须复核'

# C. 跨讲通用音变：ASR 形在 L1-25 人工稿中从未以原形出现，逐处审计零误伤。
#    合法常用词（英国/自然界/地域/灵芝/刑法…）降为 P60 并带 warning，首跑须复核。
EXTRA_RULES = [
    # 经文/公案专名
    ('自然味道', '自然外道', 85, '经文整句', None),
    ('法尔兹然', '法尔自然', 85, '经文整句', None),
    ('第一义地', '第一义谛', 85, '经文整句', None),
    ('实地菩萨', '十地菩萨', 85, '经文整句', None),
    ('1尺1寸', '一尺一寸', 85, '经文整句', None),
    ('千途一硕', '千途异说', 85, '经文整句', None),
    ('界定修行', '戒定修行', 85, '经文整句', None),
    ('当初自助', '当处自住', 85, '经文整句', None),
    ('当处自尊', '当处自真', 85, '经文整句', None),
    ('以心应法', '以心印法', 85, '经文整句', None),
    ('依法应信', '以法印心', 85, '经文整句', None),
    ('以心应心', '以心印心', 85, '经文整句', None),
    ('因你本心', '印你本心', 85, '经文整句', None),
    ('面喘心硬', '密传心印', 85, '经文整句', None),
    ('韦某结晶', '维摩诘经', 85, '经文整句', None),
    ('骑驴在焦虑', '骑驴找驴', 85, '经文整句', None),
    ('离去此去', '理屈词穷', 85, '其他', None),
    ('大幅涨走', '大富长者', 85, '经文整句', None),
    ('无休无证', '无修无证', 85, '心性见知', None),
    ('单道之路', '单刀直入', 85, '公案专名', None),
    ('班道之路', '单刀直入', 85, '公案专名', None),
    ('担当直入', '单刀直入', 85, '公案专名', None),
    ('单道直路', '单刀直入', 85, '公案专名', None),
    ('把德便用', '把得便用', 85, '公案专名', None),
    ('把德必用', '把得便用', 85, '公案专名', None),
    ('林基祖师', '临济祖师', 85, '公案专名', None),
    ('东山梁界', '洞山良价', 85, '公案专名', None),
    ('惠克塔斯', '慧可大师', 85, '公案专名', None),
    ('柳州大师', '六祖大师', 85, '公案专名', None),
    ('六柱大师', '六祖大师', 85, '公案专名', None),
    ('六处大师', '六祖大师', 85, '公案专名', None),
    ('六座大事', '六祖大师', 85, '公案专名', None),
    ('留宿大师', '六祖大师', 85, '公案专名', None),
    ('大善之事', '大善知识', 85, '其他', None),
    ('大善之时', '大善知识', 85, '其他', None),
    ('擅自是同修', '善知识同修', 85, '其他', None),
    ('善姿势', '善知识', 85, '其他', None),
    ('说放诸佛', '十方诸佛', 85, '经文整句', None),
    ('如雷杖', '如来藏', 85, '心性见知', None),
    ('如雷账', '如来藏', 85, '心性见知', None),
    ('烦恼重生', '烦恼丛生', 85, '其他', None),
    # 双字音变（ASR 形非常用词）
    ('普提', '菩提', 85, '心性见知', None),
    ('钟茹', '真如', 85, '心性见知', None),
    ('薛禅', '学禅', 85, '其他', None),
    ('胎撑', '贪嗔', 85, '其他', None),
    ('空权', '空拳', 85, '其他', None),
    ('摸牛', '牧牛', 70, '其他', None),
    ('中宝', '珍宝', 70, '其他', None),
    ('加名', '假名', 70, '心性见知', None),
    # 合法常用词：带 warning
    ('不合格', '不可得', 60, '心性见知', W_LEGAL),
    ('自然界', '自然见', 60, '心性见知', W_LEGAL),
    ('就近的', '究竟的', 60, '心性见知', W_LEGAL),
    ('默契与', '默契于', 60, '其他', W_LEGAL),
    ('英国', '因果', 60, '心性见知', W_LEGAL),
    ('地域', '地狱', 60, '其他', W_LEGAL),
    ('灵芝', '灵知', 60, '心性见知', W_LEGAL),
    ('刑法', '心法', 60, '心性见知', W_LEGAL),
    ('受气', '授记', 60, '经文整句', W_LEGAL),
    ('禅中', '禅宗', 60, '公案专名', W_LEGAL),
    ('圣剑', '圣见', 60, '心性见知', W_LEGAL),
    ('反腐', '凡夫', 60, '其他', W_LEGAL),
    ('学才', '学禅', 60, '其他', W_LEGAL),
    ('选址', '玄旨', 60, '公案专名', W_LEGAL),
    ('王爷', '黄叶', 60, '经文整句', W_LEGAL),
    ('徐敏', '须弥', 60, '经文整句', W_LEGAL),
    ('祝福他', '诸佛他', 60, '其他', W_LEGAL),
    ('六组', '六祖', 60, '公案专名', W_LEGAL),
    ('五组', '五祖', 60, '公案专名', W_LEGAL),
    ('四组', '四祖', 60, '公案专名', W_LEGAL),
    ('二组', '二祖', 60, '公案专名', W_LEGAL),
]

# D. 旧讲语境修复：通用音变改对了旧讲的字，但把原残差块劈成两块（块数 +1），
#    以整句锚定规则把该句一次修到人工稿，使旧讲三项指标均不退化。
REPAIR_RULES = [
    (5, '学生在指责英国的时候，做这些参与的英国插到最后',
     '学人在执着因果的时候，祖师就拆你的因果。拆到最后'),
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
        raise ValueError('文风排除清单未完整命中 L25 差分')
    return candidates, skipped_insert_delete, skipped_editorial, long_context_rules


def asr_texts():
    return {n: load_pair(n)[0] for n in available_lectures()}


def assert_candidate_scope(candidates, transcripts):
    asr = transcripts[SOURCE_LECTURE]
    unresolved = [rule for rule in candidates if rule['from'] not in asr]
    if unresolved:
        raise ValueError(f'{len(unresolved)} 条候选无法 literal 命中 L25 ASR')
    cross_hits = [
        (n, rule['from']) for n, text in transcripts.items() if n != SOURCE_LECTURE
        for rule in candidates if rule['from'] in text
    ]
    if cross_hits:
        raise ValueError(f'L25 候选意外命中旧讲：{cross_hits[:3]}')


def load_base_dictionary():
    dictionary = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    version = dictionary.get('meta', {}).get('version')
    backup_path = DICT_PATH.with_suffix('.v6.20.bak.json')
    if version == TARGET_VERSION:
        if not backup_path.exists() or sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('v6.21 重训需要完整且哈希匹配的 v6.20 备份')
        dictionary = json.loads(backup_path.read_text(encoding='utf-8'))
    elif version == EXPECTED_BASE_VERSION:
        if sha256_of(DICT_PATH) != EXPECTED_BASE_SHA256:
            raise ValueError('当前 v6.20 基线 SHA-256 异常，拒绝升级')
        if backup_path.exists() and sha256_of(backup_path) != EXPECTED_BASE_SHA256:
            raise ValueError('已有 v6.20 备份哈希异常，拒绝覆盖')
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
                'lectures': 'L1-25（排除 L19）',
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
        raise ValueError('v6.20 基线已含 v6.21 规则，拒绝重复叠加')
    transcripts = asr_texts()
    lectures = sorted(transcripts)

    # A. L25 差分回流
    candidates, skipped_empty, skipped_editorial, long_rules = load_candidates()
    assert_candidate_scope(candidates, transcripts)
    existing = {rule['from']: rule for rule in base_rules}
    conflicts = [r for r in candidates
                 if r['from'] in existing and existing[r['from']]['to'] != r['to']]
    if conflicts:
        raise ValueError(f'{len(conflicts)} 条新规则与 v6.20 词典目标冲突')
    l25_rules = [r for r in candidates if r['from'] not in existing]
    rules = base_rules + l25_rules

    # B. 以 L25 回流后的词典审计裸规则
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
    repair_rules = []
    for lecture, source, target in REPAIR_RULES:
        if transcripts[lecture].count(source) != 1 or any(
                source in text for n, text in transcripts.items() if n != lecture):
            raise ValueError(f'修复规则须唯一命中 L{lecture}：{source}')
        if source in {rule['from'] for rule in rules}:
            raise ValueError(f'修复规则与现有规则重复：{source}')
        repair_rules.append({
            'from': source, 'to': target, 'priority': priority_of(source),
            'category': classify(source, target), 'context_anchored': True,
            'source_lecture': lecture, 'learned_version': TARGET_VERSION,
        })
    rules = rules + repair_rules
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
    meta['source'] = '黄檗祖师《宛陵录》第 1-25 讲 ASR 与人工精校差异归纳'
    meta['total_entries'] = len(rules)
    retract_anchor = sum(1 for r in hardening_rules if r['category'] != '保护规则')
    guard_count = len(hardening_rules) - retract_anchor
    meta['changelog'].append({
        'version': TARGET_VERSION,
        'date': TARGET_DATE,
        'note': (
            f'L25 人工精校稿回流：新增 L25 上下文锚定规则 {len(l25_rules)} 条；'
            f'过滤纯增删 {skipped_empty} 块、顺稿/文风 {skipped_editorial} 块。'
            f'裸规则精度强化（_rule_audit.py，L1-25 排除 L19）：撤回净误伤裸规则 '
            f'{len(retract)} 条并以 {retract_anchor} 条历史正确语境锚定规则替代；'
            f'保留利大于弊裸规则 {len(guarded)} 条并新增保护规则 {guard_count} 条；'
            f'新增跨讲通用音变 {len(extra_rules)} 条（审计零误伤）；'
            f'旧讲语境修复锚定规则 {len(repair_rules)} 条；'
            f'{attached} 条裸规则写入 audit 精度字段。'
        ),
    })
    validate_dict(dictionary)
    assert_new_rules_fire(rules, l25_rules + hardening_rules + repair_rules, transcripts)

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
        raise ValueError('v6.20 备份写入后 SHA-256 校验失败')
    write_json_atomically(DICT_PATH, dictionary)
    validate_dict(json.loads(DICT_PATH.read_text(encoding='utf-8')))

    print(f'基线：v{EXPECTED_BASE_VERSION} / {len(base_rules)} 条')
    print(f'A. 新增 L25 规则 {len(l25_rules)} 条（纯增删 {skipped_empty}、顺稿 '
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
    print(f'D. 旧讲语境修复锚定规则 {len(repair_rules)} 条')
    for mode, source, lecture, verdict in unplaced:
        print(f'   放行：L{lecture} 的 {source}（{verdict}）无唯一窗口，随裸规则撤回而复原')
    print(f'完成：v{TARGET_VERSION} / {len(rules)} 条；备份：{backup_path}\n')
    print(f"{'讲':>3} | {'v6.20 相似度':>12} | {'v6.21 相似度':>12} | 残差 | 高置信 | 替换")
    for n in lectures:
        b, a = before[n], after[n]
        print(f'{n:>3} | {b[0]*100:>11.6f}% | {a[0]*100:>11.6f}% | '
              f'{b[1]}→{a[1]} | {b[2]}→{a[2]} | {b[3]}→{a[3]}')


if __name__ == '__main__':
    main()

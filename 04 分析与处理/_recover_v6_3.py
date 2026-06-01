#!/usr/bin/env python3
"""
v6.3 补丁 — 恢复 _upgrade_v6_3.py 中因跨标点边界被预检拒绝的规则。

原理：被拒规则的 from 去掉了 ASR 内部标点；把整篇 L8 ASR 去标点并建立
回索引映射，定位 from，取回「带原始标点的真实 ASR 子串」作为新的 from，
to 仍为精校稿真值（gold 自带正确标点）。这样规则就能命中原始 ASR。
"""
import json, re, importlib.util
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
L8_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_8_语音稿.txt'
UPGRADE = ROOT / '04 分析与处理' / '_upgrade_v6_3.py'

# 载入 _upgrade_v6_3 的 NEW_RULES
spec = importlib.util.spec_from_file_location('u63', UPGRADE)
u63 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u63)
NEW_RULES = u63.NEW_RULES

# 仅处理「去标点」字符（空白、标点、换行），保留汉字/字母/数字
STRIP = re.compile(r'[\s。，、；：？！“”‘’「」『』（）()【】《》〈〉—…·"\'\.]')

def build_index(text):
    """返回 (clean_str, pos_map) ；pos_map[i] = clean 第 i 个字符在原文的下标"""
    clean = []; pos = []
    for idx, ch in enumerate(text):
        if STRIP.match(ch):
            continue
        clean.append(ch); pos.append(idx)
    return ''.join(clean), pos

def main():
    asr = L8_ASR.read_text(encoding='utf-8')
    clean, pos = build_index(asr)

    rejected = [r for r in NEW_RULES if r['from'] not in asr]
    print(f"待恢复（被拒）规则：{len(rejected)} 条\n")

    recovered = []; failed = []
    for r in rejected:
        key = STRIP.sub('', r['from'])
        i = clean.find(key)
        if i < 0:
            failed.append(r); continue
        start = pos[i]; end = pos[i + len(key) - 1] + 1
        real_from = asr[start:end]          # 带原始标点的真实子串
        recovered.append({**r, 'from': real_from})

    print(f"  成功恢复：{len(recovered)} 条")
    print(f"  仍失败（ASR 用字本身不同，无法仅靠标点恢复）：{len(failed)} 条")
    for r in failed:
        print(f"     ✗ {r['from']}")

    # 写入词典
    dict_data = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    existing = {r['from'] for r in dict_data['rules']}
    added = 0; skipped = 0
    for r in recovered:
        if r['from'] == r['to'] or r['from'] in existing:
            skipped += 1; continue
        dict_data['rules'].append(r)
        existing.add(r['from']); added += 1

    dict_data['meta']['total_entries'] = len(dict_data['rules'])
    # 更新 v6.3 changelog 备注
    for c in dict_data['meta']['changelog']:
        if c['version'] == '6.3':
            c['note'] += f" 补丁：恢复 {added} 条跨标点经文整句（带原始标点 from）。"
    DICT_PATH.write_text(json.dumps(dict_data, ensure_ascii=False, indent=2), encoding='utf-8')

    print(f"\n✓ 已补录 {added} 条（跳过 {skipped}）。总规则数：{dict_data['meta']['total_entries']}")

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""L26 人工反馈规则学习：v6.21 -> v6.22。默认预检；--apply 门禁通过后原子升级。

这是一套人工反馈驱动的规则学习流程，不涉及神经网络参数训练。
复用生产校对器和历史残差口径；所有讲次（含身份异常 L19）均参与回归。
"""
import argparse
import csv
import json
from pathlib import Path
from _upgrade_v6_21 import classify, priority_of, sha256_of, write_json_atomically
from _residual import load_pair, residual_pairs, is_hc, normalize
from _rule_audit import judge_occurrences
from asr_proofread import apply_rules, validate_dict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '04 分析与处理'
DICT = ROOT / '处理脚本和语料/宁波口音佛教讲经_ASR词典.json'
BACKUP = DICT.with_suffix('.v6.21.bak.json')
HASHES = {
 '02 语音稿/黄檗祖师_宛陵录_26_语音稿.md': 'ce97a017cd0342c74cfaf80a7fa437315116adbd4cf62b2602f6f7ec793b0ac4',
 '03 精校稿/黄檗祖师_宛陵录_26_精校稿.md': '8f3e809c37b3d871e596605e5549c445b5e8dde4cab329024b04a2e2e2fac133',
 '04 分析与处理/L26_整列差分.tsv': 'b05142b5321bc229f93e5772552ba84a7578bb1e1933ea103c8cb64dc126f301',
}
BASE_HASH = 'c3f8146ede04c45e46c69652c8e6cf12ba5283f498e55ddca0a0e200e363ce0b'
# 差分 TSV 行号：文风/代词/补语/无明确音误，保留为人工处理事项。
EDITORIAL = {12,59,79,83,98,106,126,127,128,131,143,157,162,169,196,201,218,231}
# 跨时间戳的局部对齐误分：把被拆走的字还给原句，避免以缺字目标学习。
OVERRIDES = {
 2: '继续学习黄檗断际祖师的《宛陵录》。如此之法，得者即得，得者不自觉知，不得者亦不自觉知',
 3: '如此之法，得者即得。那么什么叫做“得”呢？这个“得”，不是得个',
 18: '得。所谓的“得”，那就是一念息下妄想心，能够认出自己本来的本心，也就是自肯了、自证了',
 19: '不得者亦不自觉知。就是说，还',
 72: '下结论、也不贴任何的标签，他甚至能够离一切相',
 73: '祖师说，这样的人',
 114: '我们的自性回光、自性',
 115: '当家做主。王子随着国王出家，是在指我',
 118: '人得菩提，遍周沙界皆得菩提。只教你莫觅，觅便失却',
 119: '祖师千言万语，就是教我',
 123: '丢失了本心。一切佛法从头到尾，都是在教我们一个“息”字',
 124: '止息的息。息下寻找的心、息下求觅的心、息下“我要开悟了”“我要见性啊”这样的心',
 174: '有一个本心',
 175: '如是千生万劫，只是寻声逐响人，虚生浪',
 215: '不去下结论了，那么境界当下就是如如',
 216: '所以这个涅槃是什么呢？祖师说“无闻、无',
 225: '空就是涅槃。这就是说，法性本自涅槃，不用去修成，只需要去认',
}

GENERAL = [('千声万级','千生万劫'),('千声万计','千生万劫'),
           ('千真万计','千生万劫'),('寻思着想','寻声逐响'),
           ('寻声着想','寻声逐响'),('绝迹绝中','绝迹绝踪')]

def metric(asr, gold, rules):
 r,b,s,p,_,_ = residual_pairs(asr,gold,rules)
 return [r,b,sum(is_hc(a,g) for a,g,_ in p),s]

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--apply',action='store_true')
 args=parser.parse_args()
 for name,digest in HASHES.items():
  if sha256_of(ROOT/name)!=digest: raise ValueError(f'训练输入已变更：{name}')
 live=json.loads(DICT.read_text())
 base_path=BACKUP if live['meta']['version']=='6.22' else DICT
 if sha256_of(base_path)!=BASE_HASH: raise ValueError('v6.21 基线哈希不匹配')
 base=json.loads(base_path.read_text());validate_dict(base)
 if base['meta']['version']!='6.21': raise ValueError('基线版本错误')
 pairs={n:load_pair(n) for n in range(1,27)}
 rules=list(base['rules']);present={r['from']:r['to'] for r in rules}
 learned=[];decisions=[]
 with (OUT/'L26_整列差分.tsv').open() as handle:
  for line,row in enumerate(csv.DictReader(handle,delimiter='\t'),2):
   source=row['from_raw']; target=OVERRIDES.get(line,row['to_punct'])
   reason=''
   if not int(row['len_a']) or not int(row['len_g']): reason='纯增删（不自动学习）'
   elif line in EDITORIAL: reason='文风或无明确音误'
   elif source not in pairs[26][0]: reason='原始 ASR 无字面命中'
   elif any(source in a for n,(a,g) in pairs.items() if n!=26): reason='旧讲也出现（暂不泛化）'
   elif source in present:
    if present[source]!=target: raise ValueError(f'目标冲突：{source}')
    reason='已有同目标规则'
   if not reason:
    rule={'from':source,'to':target,'priority':priority_of(source), 'category':classify(source,target),'context_anchored':True,'source_lecture':26,'learned_version':'6.22'}
    learned.append(rule);present[source]=target
   decisions.append([line,reason or '学习',source,target])
 rules+=learned
 general=[]
 for source,target in GENERAL:
  if source in present: raise ValueError(f'通用规则重复：{source}')
  if source not in pairs[26][0]: raise ValueError(f'通用来源未出现：{source}')
  if any(source in normalize(g) for n,(a,g) in pairs.items() if n!=19):
   raise ValueError(f'人工稿包含通用规则原形：{source}')
  help_count,harm,unknown=judge_occurrences(normalize(pairs[26][0]),normalize(pairs[26][1]),source,target)
  if harm: raise ValueError(f'通用规则局部误伤：{source}')
  rule={'from':source,'to':target,'priority':85,'category':classify(source,target),
        'source_lecture':26,'learned_version':'6.22',
        'warning':'L26 术语音误推广；新讲首次命中须结合经文和上下文复核',
        'audit':{'help':help_count,'harm':harm,'unknown':unknown,'lectures':'L26 原始局部上下文；L1-26 人工稿原形排查（排除 L19）','version':'6.22'}}
  if apply_rules('新语境：'+source+'。',[rule])[0]!='新语境：'+target+'。':
   raise ValueError('通用规则新语境测试失败')
  general.append(rule)
 rules+=general
 _,stats,_,_=apply_rules(pairs[26][0],rules)
 silent=[r for r in learned if rules.index(r) not in stats]
 if silent: raise ValueError(f'规则未触发：{[(r["from"],r["priority"]) for r in silent]}')
 before={n:metric(a,g,base['rules']) for n,(a,g) in pairs.items()}
 after={n:metric(a,g,rules) for n,(a,g) in pairs.items()}
 for n in pairs:
  b,a=before[n],after[n]
  if a[0]<b[0]-1e-12 or a[1]>b[1] or a[2]>b[2]: raise ValueError(f'L{n} 回归退化 {b} -> {a}')
  if n!=26 and apply_rules(pairs[n][0],base['rules'])[0]!=apply_rules(pairs[n][0],rules)[0]: raise ValueError(f'L{n} 输出改变')
 if after[26][0]<=before[26][0]: raise ValueError('L26 未改善')
 base['rules']=rules
 base['meta'].update(version='6.22',date='2026-10-10',total_entries=len(rules),source='黄檗祖师《宛陵录》第 1-26 讲 ASR 与人工精校差异归纳')
 base['meta']['changelog'].append({'version':'6.22','date':'2026-10-10','note':f'L26 人工反馈回流 {len(learned)} 条上下文锚定规则及 {len(general)} 条带复核提醒的术语规则；纯增删及文风不学习；修复跨时间戳对齐错分；全新规则生产可达；L1-25（含身份异常 L19）逐字输出不变；L1-26 三项质量门禁。'})
 validate_dict(base)
 with (OUT/'L26_规则学习决策.tsv').open('w') as handle:
  writer=csv.writer(handle,delimiter='\t');writer.writerow(['差分行号','决策','from','to']);writer.writerows(decisions)
 result={'base_version':'6.21','target_version':'6.22','base_sha256':BASE_HASH,'training_hashes':HASHES,'learned':len(learned),'general':general,'total':len(rules),'before':before,'after':after,'old_outputs_identical':True,'L19_note':'ASR 与 L21 相同，仍参与输出及指标回归；指标不是有效准确率证据'}
 write_json_atomically(OUT/'L26_v6.22回归指标.json',result)
 if args.apply:
  if BACKUP.exists() and sha256_of(BACKUP)!=BASE_HASH: raise ValueError('备份冲突')
  if not BACKUP.exists(): BACKUP.write_bytes(base_path.read_bytes())
  write_json_atomically(DICT,base)
  validate_dict(json.loads(DICT.read_text()))
 for n in pairs: print(f'L{n}: {before[n]} -> {after[n]}')
 print(f'新增锚定 {len(learned)} + 通用 {len(general)}，总数 {len(rules)}；'+('已升级' if args.apply else '预检通过'))

if __name__=='__main__': main()

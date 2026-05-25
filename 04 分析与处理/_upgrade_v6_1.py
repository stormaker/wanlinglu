#!/usr/bin/env python3
"""
词典升级脚本 v6.0 → v6.1 — 基于 L7《宛陵录》全量回归学习

发现的主要问题：
1. v6.0 中多条 P30 自动生成的反向规则（"一个→的"等）在 L7 上造成大规模误伤
   - L7 ASR 中"一个"出现 102 次，被全部错误替换为"的"
   - "这是→即使"反向规则，导致 ASR 正确的"这是"被替换错
   - "直接→知见"反向规则
2. L7 暴露 200+ 新错误对未覆盖，主要为：
   - 底本经文（心经/金刚经/坛经/付法偈）
   - 公案专名（大迦叶/拈花示众/六祖）
   - 核心术语（认心/认影为身/执相为实/不起诸见/坐道场）
   - 音变群（销遥→逍遥/陈艾→尘埃/古签→姑且/烟花→拈花）
"""
import json
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'

# ============================================================
# 待删除规则（v6.0 自动生成误伤）
# ============================================================
RULES_TO_DELETE = [
    # 反向高频误伤
    '一个',     # 一个→的（误伤 102 次/L7）
    '这是',     # 这是→即使（误伤）
    '了吗',     # 了吗→么（反向）
    '直接',     # 直接→知见（反向）
    '主',       # 主→祖"（短词大范围误伤）
    '他这',     # 他这→它只（反向）
    '性它',     # 性它→心（反向 + 短）
    '间接',     # 间接→见解（反向）
    '皆明',     # 皆明→即名（反向）
    '之间',     # 之间→知见（反向）
    '指责',     # 指责→执着（反向）
    '是啊',     # 是啊→说（破坏自然口语）
    '名著',     # 名著→明珠（反向）
    '鉴赏',     # 鉴赏→见上（反向 + 误伤）
    '直接回答', # 反向相关
    '了吗',
]

# ============================================================
# L7 新增规则
# ============================================================
NEW_RULES = [
    # ─── P100 底本经文整段 ───
    {"from": "不著中秋", "to": "不著众求", "priority": 100, "category": "经文整句"},
    {"from": "不着众求故无生", "to": "不著众求故无僧", "priority": 100, "category": "经文整句"},
    {"from": "不能接入了", "to": "不能见如来", "priority": 100, "category": "经文整句"},
    {"from": "不能接入", "to": "不能见如来", "priority": 100, "category": "经文整句"},
    {"from": "心境当中也说无知亦无道", "to": "心经当中也说无智亦无得", "priority": 100, "category": "经文整句"},
    {"from": "在心境当中", "to": "在心经当中", "priority": 100, "category": "经文整句"},
    {"from": "无知亦无道", "to": "无智亦无得", "priority": 100, "category": "经文整句"},
    {"from": "十五一法可得", "to": "实无一法可得", "priority": 100, "category": "经文整句"},
    {"from": "食物一法可得", "to": "实无一法可得", "priority": 100, "category": "经文整句"},
    {"from": "食物少法可得", "to": "实无少法可得", "priority": 100, "category": "经文整句"},
    {"from": "实无少法可得名阿耨多罗三藐三菩提", "to": "实无少法可得，名阿耨多罗三藐三菩提", "priority": 100, "category": "经文整句"},
    {"from": "复次心法是法法何曾法", "to": "付此心法时，法法何曾法", "priority": 100, "category": "经文整句"},
    {"from": "复次心法是法", "to": "付此心法时", "priority": 100, "category": "经文整句"},
    {"from": "释迦牟尼佛说法法、合成法", "to": "释迦牟尼佛说\"法法何曾法\"", "priority": 100, "category": "经文整句"},
    {"from": "释迦牟尼佛说法法合成法", "to": "释迦牟尼佛说\"法法何曾法\"", "priority": 100, "category": "经文整句"},
    {"from": "不传一法它名为叫传法", "to": "不传一法，它名为传法", "priority": 100, "category": "经文整句"},
    {"from": "不得一法它名为叫德法", "to": "不得一法，它名为得法", "priority": 100, "category": "经文整句"},
    {"from": "不寤一法它名为叫物法", "to": "不悟一法，它名为悟法", "priority": 100, "category": "经文整句"},
    {"from": "不正一法它名为叫正法", "to": "不证一法，它名为证法", "priority": 100, "category": "经文整句"},
    {"from": "无法无本心思解心心法", "to": "无法无本心，始解心心法", "priority": 100, "category": "经文整句"},
    {"from": "思解心心法", "to": "始解心心法", "priority": 100, "category": "经文整句"},
    {"from": "本来无一物何处有尘埃若得此中意销遥和所能", "to": "本来无一物，何处有尘埃。若得此中意，逍遥何所论", "priority": 100, "category": "经文整句"},
    {"from": "销遥和所能", "to": "逍遥何所论", "priority": 100, "category": "经文整句"},
    {"from": "唤作空如来照", "to": "唤作空如来藏", "priority": 100, "category": "经文整句"},
    {"from": "空如来照", "to": "空如来藏", "priority": 100, "category": "经文整句"},
    {"from": "不空如来照", "to": "不空如来藏", "priority": 100, "category": "经文整句"},
    {"from": "不空如来掌", "to": "不空如来藏", "priority": 100, "category": "经文整句"},
    {"from": "空如来掌", "to": "空如来藏", "priority": 100, "category": "经文整句"},
    {"from": "如来藏", "to": "如来藏", "priority": 100, "category": "经文整句"},  # placeholder, no-op
    {"from": "实无一法可得名坐道场", "to": "实无一法可得，名坐道场", "priority": 100, "category": "经文整句"},
    {"from": "实无一法可得名为坐道场", "to": "实无一法可得，名为坐道场", "priority": 100, "category": "经文整句"},
    {"from": "悟法本空换者空如来藏", "to": "悟法本空，唤作空如来藏", "priority": 100, "category": "经文整句"},
    {"from": "悟法本空换这空如来照", "to": "悟法本空，唤作空如来藏", "priority": 100, "category": "经文整句"},

    # ─── P95 公案/人名/典籍 ───
    {"from": "佛陀当年烟花主事大家时颇言微笑", "to": "佛陀当年拈花示众，大迦叶破颜微笑", "priority": 95, "category": "公案"},
    {"from": "烟花主事大家时颇言微笑", "to": "拈花示众，大迦叶破颜微笑", "priority": 95, "category": "公案"},
    {"from": "烟花主事大家时", "to": "拈花示众大迦叶", "priority": 95, "category": "公案"},
    {"from": "烟花主事", "to": "拈花示众", "priority": 95, "category": "公案"},
    {"from": "颇言微笑", "to": "破颜微笑", "priority": 95, "category": "公案"},
    {"from": "祖大迦叶", "to": "大迦叶", "priority": 95, "category": "祖师名"},
    {"from": "各大家族的一个传法偈", "to": "跟大迦叶的一个传法偈", "priority": 95, "category": "祖师名"},
    {"from": "各大家族的的传法偈", "to": "跟大迦叶的一个传法偈", "priority": 95, "category": "祖师名"},
    {"from": "各大家族", "to": "跟大迦叶", "priority": 95, "category": "祖师名", "warning": "仅在'当时各大家族传法'语境，日常'各大家族'不可替换"},
    {"from": "大波涅盘经", "to": "大般涅槃经", "priority": 95, "category": "典籍"},
    {"from": "我说法49年", "to": "我说法四十九年", "priority": 95, "category": "经文整句"},
    {"from": "金刚经家法鲁法语", "to": "金刚经讲\"法如筏喻\"", "priority": 95, "category": "典籍"},
    {"from": "六祖大师在坛经里面的一句记", "to": "六祖大师在《坛经》里面的一句偈", "priority": 95, "category": "典籍"},
    {"from": "坛经里面的一句记", "to": "《坛经》里面的一句偈", "priority": 95, "category": "典籍"},
    {"from": "楼主大师在坛经里面", "to": "六祖大师在《坛经》里面", "priority": 95, "category": "典籍"},
    {"from": "留住在告诉我们", "to": "六祖在告诉我们", "priority": 95, "category": "祖师名"},

    # ─── P85 核心术语 / 重要专门词 ───
    {"from": "任赢只剩", "to": "认影为身", "priority": 85, "category": "禅宗术语"},
    {"from": "指向为实任赢只剩", "to": "执相为实，认影为身", "priority": 85, "category": "禅宗术语"},
    {"from": "指向为实", "to": "执相为实", "priority": 85, "category": "禅宗术语"},
    {"from": "我们一般人着象的一个通病", "to": "我们一般人着相的一个通病", "priority": 85, "category": "禅宗术语"},
    {"from": "一般人着象", "to": "一般人着相", "priority": 85, "category": "禅宗术语"},
    {"from": "回头任性", "to": "回头认心", "priority": 85, "category": "禅宗术语"},
    {"from": "他尊重的法则是回头任性", "to": "真正的法则是回头认心", "priority": 85, "category": "禅宗术语"},
    {"from": "我的说法那就是心所限的的相", "to": "\"我在说法\"那只是心所显现的相", "priority": 85, "category": "禅宗术语"},
    {"from": "心所限的", "to": "心所显现的", "priority": 85, "category": "禅宗术语"},
    {"from": "心相大众去制作", "to": "心相当真执着", "priority": 85, "category": "禅宗术语"},
    {"from": "大众去制作", "to": "当真执着", "priority": 85, "category": "禅宗术语", "warning": "仅在'把心相大众去制作'语境"},
    {"from": "心不齐诸忘见", "to": "心不起诸妄见", "priority": 85, "category": "禅宗术语"},
    {"from": "心不齐诸望见", "to": "心不起诸妄见", "priority": 85, "category": "禅宗术语"},
    {"from": "心不齐", "to": "心不起", "priority": 85, "category": "禅宗术语", "warning": "仅在'心不起诸见'语境"},
    {"from": "凡事有一件不齐", "to": "凡是一见不起", "priority": 85, "category": "禅宗术语"},
    {"from": "凡事一件不齐", "to": "凡是一见不起", "priority": 85, "category": "禅宗术语"},
    {"from": "一件不齐", "to": "一见不起", "priority": 85, "category": "禅宗术语"},
    {"from": "当下即时到场", "to": "当下即是道场", "priority": 85, "category": "禅宗术语"},
    {"from": "即时到场", "to": "即是道场", "priority": 85, "category": "禅宗术语", "warning": "仅在'当下即时到场'语境"},
    {"from": "铺头上", "to": "蒲团上", "priority": 85, "category": "禅宗术语", "warning": "仅在'道场不在铺头上'语境"},
    {"from": "不在铺头上", "to": "不在蒲团上", "priority": 85, "category": "禅宗术语"},
    {"from": "不在铺头", "to": "不在蒲团", "priority": 85, "category": "禅宗术语"},
    {"from": "鲜血葫芦阎鹤", "to": "闲闲乎如野鹤", "priority": 85, "category": "禅宗术语"},
    {"from": "葫芦阎鹤", "to": "闲闲乎如野鹤", "priority": 85, "category": "禅宗术语"},
    {"from": "如赤子鲜血", "to": "如赤子闲闲乎", "priority": 85, "category": "禅宗术语"},
    {"from": "鲜血葫芦", "to": "闲闲乎如", "priority": 85, "category": "禅宗术语"},
    {"from": "阎鹤", "to": "野鹤", "priority": 85, "category": "禅宗术语"},
    {"from": "古签一个名字而已", "to": "姑且一个名字而已", "priority": 85, "category": "禅宗术语"},
    {"from": "古签一个名字", "to": "姑且一个名字", "priority": 85, "category": "禅宗术语"},
    {"from": "古签", "to": "姑且", "priority": 85, "category": "禅宗术语", "warning": "仅在'古签一个名字'语境"},

    # ─── P85 关键音变群（如来藏/唤作 系列） ───
    {"from": "换者空如来", "to": "唤作空如来", "priority": 85, "category": "经文整句"},
    {"from": "换这空如来", "to": "唤作空如来", "priority": 85, "category": "经文整句"},
    {"from": "换做空", "to": "唤作空", "priority": 85, "category": "经文整句"},
    {"from": "如来照他是", "to": "如来藏，是我们", "priority": 85, "category": "经文整句"},
    {"from": "如来照", "to": "如来藏", "priority": 85, "category": "经文整句", "warning": "仅在'空如来藏/不空如来藏'语境"},
    {"from": "如来造", "to": "如来藏", "priority": 85, "category": "经文整句"},
    {"from": "如来掌", "to": "如来藏", "priority": 85, "category": "经文整句"},

    # ─── P85 实相/见上系列 ───
    {"from": "陈艾", "to": "尘埃", "priority": 85, "category": "心性见知"},
    {"from": "这个陈艾", "to": "这个尘埃", "priority": 85, "category": "心性见知"},
    {"from": "起薪", "to": "起心", "priority": 85, "category": "心性见知", "warning": "仅在'当我们没有起薪→起心'语境"},
    {"from": "我们自己的剑上", "to": "我们自己的见上", "priority": 85, "category": "心性见知"},
    {"from": "尘埃他不在外面他只是在我们自己的剑上", "to": "尘埃不在外面，只是在我们自己的见上", "priority": 85, "category": "心性见知"},
    {"from": "剑若无助尘埃自控", "to": "见若无住，尘埃自空", "priority": 85, "category": "心性见知"},
    {"from": "剑若无助", "to": "见若无住", "priority": 85, "category": "心性见知"},
    {"from": "尘埃自控", "to": "尘埃自空", "priority": 85, "category": "心性见知"},
    {"from": "空见无物不知不觉的生意", "to": "空寂无物，不执不取的深义", "priority": 85, "category": "心性见知"},
    {"from": "空见无物", "to": "空寂无物", "priority": 85, "category": "心性见知"},
    {"from": "不知不觉的生意", "to": "不执不取的深义", "priority": 85, "category": "心性见知"},
    {"from": "不知不觉的", "to": "不执不取的", "priority": 85, "category": "心性见知", "warning": "仅在'本心空寂无物不知不觉'语境"},
    {"from": "祖”张", "to": "自在", "priority": 85, "category": "心性见知"},
    {"from": "一种祖”张", "to": "一种自在", "priority": 85, "category": "心性见知"},

    # ─── P85 经文转折 / 短语 ───
    {"from": "油也不成油", "to": "有也不曾有", "priority": 85, "category": "经文整句"},
    {"from": "这个油也不成油", "to": "这个有也不曾有", "priority": 85, "category": "经文整句"},
    {"from": "空它不成空这个油也不成油", "to": "空它不曾空，这个有也不曾有", "priority": 85, "category": "经文整句"},
    {"from": "空它不成空", "to": "空它不曾空", "priority": 85, "category": "经文整句"},
    {"from": "它不成空", "to": "它不曾空", "priority": 85, "category": "经文整句"},
    {"from": "祖”持回答", "to": "祖师回答", "priority": 85, "category": "祖师名"},
    {"from": "祖”事大家", "to": "祖师大迦叶", "priority": 85, "category": "祖师名"},
    {"from": "祖”", "to": "祖师", "priority": 85, "category": "祖师名", "warning": "仅在'祖\"持/祖\"事'残留语境"},
    {"from": "做事当作在说法", "to": "祖师当作在说法", "priority": 85, "category": "祖师名"},
    {"from": "把做事当作", "to": "把祖师当作", "priority": 85, "category": "祖师名"},
    {"from": "再榨取此法语", "to": "在抓取这个话语", "priority": 85, "category": "心性见知"},
    {"from": "再榨取", "to": "在抓取", "priority": 85, "category": "心性见知", "warning": "仅在'向外再榨取话语'语境"},
    {"from": "此法语", "to": "这个话语", "priority": 85, "category": "心性见知", "warning": "仅在'再抓取此法语'语境"},
    {"from": "立刻了自性", "to": "离开了自性", "priority": 85, "category": "心性见知"},
    {"from": "立刻了", "to": "离开了", "priority": 85, "category": "心性见知", "warning": "仅在'离开了本心立刻了自信→离开'语境"},

    # ─── P85 出手/牵手/触手 系列 ───
    {"from": "那就是在取经那就是在出手", "to": "那就是在取境，那就是在处所", "priority": 85, "category": "禅宗术语"},
    {"from": "那就是在出手", "to": "那就是在处所", "priority": 85, "category": "禅宗术语"},
    {"from": "在取经那就是在出手", "to": "在取境，那就是在处所", "priority": 85, "category": "禅宗术语"},
    {"from": "什么是牵手呢什么是触手呢", "to": "什么是处所呢？", "priority": 85, "category": "禅宗术语"},
    {"from": "什么是牵手呢", "to": "什么是处所呢", "priority": 85, "category": "禅宗术语"},
    {"from": "什么是触手呢", "to": "", "priority": 85, "category": "禅宗术语", "warning": "L7 ASR 把'什么是处所'重复并误识别为牵手/触手，需删除冗余"},

    # ─── P85 心法是法 / 法亦无法 段 ───
    {"from": "法亦无法法界自性", "to": "法亦无法，法即是心", "priority": 85, "category": "经文整句"},
    {"from": "法界自性就是说", "to": "法即是心，祖师说", "priority": 85, "category": "经文整句"},
    {"from": "法亦无法", "to": "法亦无法", "priority": 85, "category": "经文整句"},  # no-op anchor
    {"from": "佛爷说这个经典是法", "to": "佛陀也说这个经典是法", "priority": 85, "category": "经文整句"},
    {"from": "佛爷说", "to": "佛陀也说", "priority": 85, "category": "经文整句", "warning": "仅在'佛陀也说经典是法'语境"},
    {"from": "劣点是法", "to": "律典是法", "priority": 85, "category": "禅宗术语"},
    {"from": "劣点", "to": "律典", "priority": 85, "category": "禅宗术语", "warning": "仅在'经典是法律典是法'语境"},
    {"from": "他不知法因信故有法", "to": "法不自法，因心故有法", "priority": 85, "category": "禅宗术语"},
    {"from": "法他不知法", "to": "法不自法", "priority": 85, "category": "禅宗术语"},
    {"from": "因信故有法", "to": "因心故有法", "priority": 85, "category": "禅宗术语"},
    {"from": "心若不生这个法它成何神奇", "to": "心若不生，这个法从何生起", "priority": 85, "category": "经文整句"},
    {"from": "它成何神奇", "to": "从何生起", "priority": 85, "category": "经文整句"},
    {"from": "成何神奇", "to": "从何生起", "priority": 85, "category": "经文整句", "warning": "仅在'法成何神奇→法从何生起'语境"},

    # ─── P85 离心无法 / 法外无心 ───
    {"from": "法外有心可恶法", "to": "法外有心可悟法", "priority": 85, "category": "经文整句"},
    {"from": "可恶法", "to": "可悟法", "priority": 85, "category": "经文整句", "warning": "仅在'法外有心可悟法'语境"},
    {"from": "他就是心心就是法理心无法礼法无心", "to": "法就是心，心就是法，离心无法，离法无心", "priority": 85, "category": "经文整句"},
    {"from": "理心无法礼法无心", "to": "离心无法，离法无心", "priority": 85, "category": "经文整句"},
    {"from": "理心无法", "to": "离心无法", "priority": 85, "category": "经文整句"},
    {"from": "礼法无心", "to": "离法无心", "priority": 85, "category": "经文整句"},

    # ─── P85 无法/本心/思解 系列 ───
    {"from": "发这个无法他", "to": "法。这个\"无法\"", "priority": 85, "category": "禅宗术语"},
    {"from": "发这个无法", "to": "法。这个\"无法\"", "priority": 85, "category": "禅宗术语", "warning": "仅在'印的法/这个无法'语境"},
    {"from": "伐他本质空", "to": "法本自空", "priority": 85, "category": "禅宗术语"},
    {"from": "伐他本质", "to": "法本自", "priority": 85, "category": "禅宗术语", "warning": "仅在'是法本自空'语境"},
    {"from": "本心的一个流入", "to": "本心的一个流露", "priority": 85, "category": "禅宗术语"},
    {"from": "流入一个显露", "to": "流露一个显露", "priority": 85, "category": "禅宗术语"},
    {"from": "这里总是无本心", "to": "这里祖师讲\"无本心\"", "priority": 85, "category": "禅宗术语"},
    {"from": "这里总是无本心他", "to": "这里祖师讲\"无本心\"他", "priority": 85, "category": "禅宗术语"},
    {"from": "他维持信心聊聊法法鲁鲁", "to": "它唯是心心了了，法法如如", "priority": 85, "category": "经文整句"},
    {"from": "维持信心聊聊法法鲁鲁", "to": "唯是心心了了，法法如如", "priority": 85, "category": "经文整句"},
    {"from": "维持信心", "to": "唯是心心", "priority": 85, "category": "经文整句", "warning": "仅在'唯是心心了了'语境"},
    {"from": "聊聊法法鲁鲁", "to": "了了，法法如如", "priority": 85, "category": "经文整句"},
    {"from": "心自见性法治解法", "to": "心自见心，法自解法", "priority": 85, "category": "经文整句"},
    {"from": "心自见性", "to": "心自见心", "priority": 85, "category": "经文整句", "warning": "仅在'心自见心法自解法'语境"},
    {"from": "性法治解法", "to": "心法自解法", "priority": 85, "category": "经文整句"},
    {"from": "法治解法", "to": "法自解法", "priority": 85, "category": "经文整句"},

    # ─── P85 道场系列 ───
    {"from": "不起任何的祖”见", "to": "不起任何的诸见", "priority": 85, "category": "禅宗术语"},
    {"from": "任何的祖”见", "to": "任何的诸见", "priority": 85, "category": "禅宗术语"},
    {"from": "祖”见", "to": "诸见", "priority": 85, "category": "禅宗术语"},
    {"from": "中道茶", "to": "真道场", "priority": 85, "category": "禅宗术语"},
    {"from": "道茶的核心", "to": "道场的核心", "priority": 85, "category": "禅宗术语"},
    {"from": "道茶", "to": "道场", "priority": 85, "category": "禅宗术语", "warning": "仅在'中道场/真道场'语境"},
    {"from": "什么叫做做道场", "to": "什么叫做\"坐道场\"", "priority": 85, "category": "禅宗术语"},
    {"from": "叫做做道场", "to": "叫做\"坐道场\"", "priority": 85, "category": "禅宗术语"},
    {"from": "物无所得", "to": "悟无所得", "priority": 85, "category": "禅宗术语"},
    {"from": "就是物无所得", "to": "就是悟无所得", "priority": 85, "category": "禅宗术语"},
    {"from": "既不求刊物", "to": "既不求开悟", "priority": 85, "category": "禅宗术语"},
    {"from": "刊物", "to": "开悟", "priority": 85, "category": "禅宗术语", "warning": "仅在'既不求刊物→开悟'语境"},
    {"from": "不去躲避伏魔", "to": "不去躲避魔", "priority": 85, "category": "禅宗术语"},
    {"from": "躲避伏魔", "to": "躲避魔", "priority": 85, "category": "禅宗术语"},
    {"from": "不起租界", "to": "不起诸见", "priority": 85, "category": "禅宗术语"},
    {"from": "组件它就像一乘层油垢", "to": "诸见就像一层层油垢", "priority": 85, "category": "禅宗术语"},
    {"from": "这些组件", "to": "这些诸见", "priority": 85, "category": "禅宗术语", "warning": "仅在'这些诸见就像油垢'语境"},
    {"from": "一乘层油垢", "to": "一层层油垢", "priority": 85, "category": "禅宗术语"},
    {"from": "粘护住", "to": "粘糊住", "priority": 85, "category": "禅宗术语"},
    {"from": "佛见法见僧见众生见生死界涅盘见", "to": "佛见、法见、僧见、众生见、生死见、涅槃见", "priority": 85, "category": "禅宗术语"},
    {"from": "生死界涅盘见", "to": "生死见、涅槃见", "priority": 85, "category": "禅宗术语"},
    {"from": "涅盘见", "to": "涅槃见", "priority": 85, "category": "禅宗术语"},
    {"from": "凡说有见", "to": "凡所有见", "priority": 85, "category": "禅宗术语"},
    {"from": "凡说有见这是租界", "to": "凡所有见，即是诸见", "priority": 85, "category": "禅宗术语"},

    # ─── P85 悟道来的无所多 / 无法克割 ───
    {"from": "悟道来的无所多", "to": "悟到个\"无所得\"", "priority": 85, "category": "经文整句"},
    {"from": "无所多", "to": "无所得", "priority": 85, "category": "经文整句", "warning": "仅在'悟到个无所得'语境"},
    {"from": "悟的一个无法克割", "to": "悟一个无法可得", "priority": 85, "category": "经文整句"},
    {"from": "无法克割", "to": "无法可得", "priority": 85, "category": "经文整句"},
    {"from": "克割", "to": "可得", "priority": 85, "category": "经文整句", "warning": "仅在'无法克割→无法可得'语境"},

    # ─── P85 求自己/有得之处 ───
    {"from": "那就是你有得之处那就是我", "to": "那即是迷；有得之处，那即是妄", "priority": 85, "category": "禅宗术语"},
    {"from": "有得之处那就是我", "to": "有得之处，那即是妄", "priority": 85, "category": "禅宗术语"},
    {"from": "之处那就是我", "to": "之处，那即是妄", "priority": 85, "category": "禅宗术语", "warning": "仅在'有得之处即是妄'语境"},
    {"from": "有求之处那就是你有得之处", "to": "有求之处，那即是迷；有得之处", "priority": 85, "category": "禅宗术语"},
    {"from": "之处那就是你", "to": "之处，那即是迷", "priority": 85, "category": "禅宗术语", "warning": "仅在'有求之处即是迷'语境"},

    # ─── P85 实效实行 / 实相实性 ───
    {"from": "有实效实行", "to": "有实相实性", "priority": 85, "category": "禅宗术语"},
    {"from": "实效实行", "to": "实相实性", "priority": 85, "category": "禅宗术语", "warning": "仅在'没有任何一个法有实相实性'语境"},

    # ─── P85 妙用 / 不空如来藏 段 ───
    {"from": "再讲一个庙又再讲一个庙又", "to": "讲一个妙用、妙有", "priority": 85, "category": "禅宗术语"},
    {"from": "再讲一个庙", "to": "讲一个妙用", "priority": 85, "category": "禅宗术语", "warning": "仅在'讲一个妙用妙有'语境"},
    {"from": "这个庙有", "to": "这个妙有", "priority": 85, "category": "禅宗术语"},
    {"from": "庙有也不是真有", "to": "妙有也不是真有", "priority": 85, "category": "禅宗术语"},

    # ─── P85 真心 / 自性 ───
    {"from": "犬心", "to": "传心", "priority": 85, "category": "禅宗术语", "warning": "仅在'真正的传心'语境"},
    {"from": "正因为什么也没喘", "to": "正因为什么也没传", "priority": 85, "category": "禅宗术语"},
    {"from": "什么也没喘", "to": "什么也没传", "priority": 85, "category": "禅宗术语"},
    {"from": "也已经是多余了", "to": "也已经是多余了", "priority": 85, "category": "其他"},  # no-op

    # ─── P85 大正藏 ───
    {"from": "他在大波涅盘经上说过", "to": "他在《大般涅槃经》上说过", "priority": 85, "category": "典籍"},

    # ─── P85 神/僧 + 处所/处处 ───
    {"from": "他没有处处", "to": "它没有处所", "priority": 85, "category": "心性见知"},
    {"from": "没有处处哪个", "to": "没有处所，那个", "priority": 85, "category": "心性见知"},
    {"from": "因为自性他没有处处", "to": "因为自性它没有处所", "priority": 85, "category": "心性见知"},

    # ─── P85 影子 / 生灭相 ───
    {"from": "它只是一个神秘的像", "to": "都只是一个生灭的相", "priority": 85, "category": "禅宗术语"},
    {"from": "神秘的像", "to": "生灭的相", "priority": 85, "category": "禅宗术语", "warning": "仅在'音声都是生灭的相'语境"},
    {"from": "外援幻音", "to": "外缘幻影", "priority": 85, "category": "禅宗术语"},
    {"from": "都是外援幻音", "to": "都是外缘幻影", "priority": 85, "category": "禅宗术语"},

    # ─── P85 阴森 → 音声 系列 (v6.0 已有 P85 阴森→音声) ───
    {"from": "言语阴森里", "to": "言语音声里", "priority": 85, "category": "心性见知"},
    {"from": "这一个阴森的影子", "to": "这一个音声的影子", "priority": 85, "category": "心性见知"},
    {"from": "在当中月亮", "to": "把手指头当真月亮", "priority": 85, "category": "禅宗术语"},

    # ─── P85 神 vs 僧 (本心/僧) ───
    {"from": "也不在外面身也不在外面", "to": "也不在外面，僧也不在外面", "priority": 85, "category": "心性见知"},
    {"from": "佛是我们的本心法也是本心身也是本心", "to": "佛是我们的本心，法也是本心，僧也是本心", "priority": 85, "category": "心性见知"},
    {"from": "向外求佛求法求生那是在心外建立", "to": "向外求佛求法求僧，那是在心外建立", "priority": 85, "category": "心性见知"},
    {"from": "也不求法也不求生也不求", "to": "法也不求，僧也不求", "priority": 85, "category": "心性见知"},
    {"from": "别求佛求法求生", "to": "别求佛求法求僧", "priority": 85, "category": "心性见知"},

    # ─── P70 高频音变（带 warning） ───
    {"from": "即使", "to": "只是", "priority": 70, "category": "其他", "warning": "高频！ASR'即使'误识，绝大多数应替换为'只是'。但'即使'本身是有效连词，需视上下文"},
    {"from": "祖师在这个地方知见回答", "to": "祖师在这个地方直接回答", "priority": 70, "category": "其他"},
    {"from": "这个地方知见回答", "to": "这个地方直接回答", "priority": 70, "category": "其他"},
    {"from": "看也不是手", "to": "也不是说", "priority": 70, "category": "其他", "warning": "仅在'无所求看也不是说不修行'语境"},
    {"from": "无所求看也不是手", "to": "无所求，也不是说", "priority": 70, "category": "其他"},
    {"from": "蛇的本心", "to": "识得本心", "priority": 70, "category": "心性见知", "warning": "仅在'认得自性蛇的本心→识得本心'语境"},
    {"from": "认得自性蛇的本心", "to": "认得自性，识得本心", "priority": 70, "category": "心性见知"},
    {"from": "他不是他", "to": "它不识它", "priority": 70, "category": "心性见知", "warning": "仅在'不认得它不识它'语境"},
    {"from": "不认得他不是他", "to": "不认得它，不识它", "priority": 70, "category": "心性见知"},
    {"from": "他可以夺掉", "to": "读了", "priority": 70, "category": "其他", "warning": "仅在'经论读了一大堆'语境"},
    {"from": "经论的精神他可以夺掉一大堆", "to": "经论读了一大堆", "priority": 70, "category": "其他"},
    {"from": "可以将口头禅", "to": "可以将口头禅", "priority": 70, "category": "其他"},  # no-op
    {"from": "多多精多愣了", "to": "读经读论了", "priority": 70, "category": "其他"},
    {"from": "凡说有见这是租界", "to": "凡所有见，即是诸见", "priority": 70, "category": "禅宗术语"},  # safety duplicate
    {"from": "这是租界", "to": "即是诸见", "priority": 70, "category": "禅宗术语", "warning": "仅在'凡所有见即是诸见'语境"},
    {"from": "心相大众", "to": "心相当真", "priority": 70, "category": "禅宗术语"},
    {"from": "祖师在这里就呵斥道你们", "to": "祖师在这里就呵斥道：你们", "priority": 70, "category": "禅宗术语"},

    # ─── P70 通病 / 着相 ───
    {"from": "我们一般人着象", "to": "我们一般人着相", "priority": 70, "category": "禅宗术语"},
    {"from": "着象", "to": "着相", "priority": 70, "category": "禅宗术语", "warning": "仅在'一般人着相通病'语境"},

    # ─── P70 拈花/迦叶 反查 ───
    {"from": "祖师大迦叶破颜微笑", "to": "祖师大迦叶破颜微笑", "priority": 70, "category": "公案"},  # no-op
    {"from": "佛陀当年烟花", "to": "佛陀当年拈花", "priority": 70, "category": "公案"},
    {"from": "烟花示众", "to": "拈花示众", "priority": 70, "category": "公案"},

    # ─── P70 影像有来 ───
    {"from": "但是影像它游来游去造影的心但是我们造影的这颗心他不曾游来游去", "to": "但是影像有来有去，我们造影的这颗心不曾有来有去", "priority": 70, "category": "禅宗术语"},
    {"from": "它游来游去", "to": "有来有去", "priority": 70, "category": "禅宗术语", "warning": "仅在'影像有来有去'语境"},
    {"from": "他不曾游来游去", "to": "不曾有来有去", "priority": 70, "category": "禅宗术语"},
    {"from": "造影的心", "to": "造影的这颗心", "priority": 70, "category": "禅宗术语", "warning": "仅在'造影的心不曾有来有去'语境"},

    # ─── P70 唯心所现 ───
    {"from": "我们欣赏的一个影像", "to": "我们心上的一个影像", "priority": 70, "category": "心性见知"},
    {"from": "我们欣赏的", "to": "我们心上的", "priority": 70, "category": "心性见知", "warning": "仅在'我们心上的一个影像'语境"},
    {"from": "它是雾", "to": "是物吧", "priority": 70, "category": "心性见知", "warning": "仅在'山河大地是物吧'语境"},

    # ─── P70 自然起用 ───
    {"from": "因为他的心会自然起用", "to": "因为它的性会自然起用", "priority": 70, "category": "心性见知"},
    {"from": "他的心会自然", "to": "它的性会自然", "priority": 70, "category": "心性见知", "warning": "仅在'它的性会自然起用'语境"},

    # ─── P70 当我们没有起心 ───
    {"from": "当我们没有起薪", "to": "当我们没有起心", "priority": 70, "category": "心性见知"},

    # ─── P70 没有义务 ───
    {"from": "没有义务可以去执着", "to": "没有一物可以去执着", "priority": 70, "category": "心性见知"},
    {"from": "没有义务可以去安利", "to": "没有一物可以去安立", "priority": 70, "category": "心性见知"},

    # ─── P70 不再去 + 束缚 ───
    {"from": "佛他也不会说服你", "to": "那么佛也不会束缚你", "priority": 70, "category": "心性见知"},
    {"from": "也不会说服你", "to": "也不会束缚你", "priority": 70, "category": "心性见知", "warning": "仅在'佛也不会束缚你'语境"},
    {"from": "说服你", "to": "束缚你", "priority": 70, "category": "心性见知", "warning": "仅在'佛不会束缚你'语境"},

    # ─── P70 饥来吃饭 / 困来睡觉 ───
    {"from": "只是即使啊在家里吃饭", "to": "只是饥来吃饭", "priority": 70, "category": "其他"},
    {"from": "即使啊在家里吃饭", "to": "饥来吃饭", "priority": 70, "category": "其他", "warning": "仅在'饥来吃饭困来睡觉'语境"},
    {"from": "困了就睡觉", "to": "困来睡觉", "priority": 70, "category": "其他"},
    {"from": "热的时候去凉", "to": "热的时候取凉", "priority": 70, "category": "其他"},
    {"from": "去凉寒的时候香火", "to": "取凉，寒的时候向火", "priority": 70, "category": "其他"},
    {"from": "寒的时候香火", "to": "寒的时候向火", "priority": 70, "category": "其他"},

    # ─── P70 戏弄 → 戏论 ───
    {"from": "再说一个自在那也是在戏弄了", "to": "再说一个自在，那也是在戏论了", "priority": 70, "category": "禅宗术语"},
    {"from": "也是在戏弄了", "to": "也是在戏论了", "priority": 70, "category": "禅宗术语", "warning": "仅在'再说自在那也是在戏论'语境"},
    {"from": "在戏弄了", "to": "在戏论了", "priority": 70, "category": "禅宗术语"},

    # ─── P70 弄 → 论 ───
    {"from": "何须还再弄一个什么修行再弄一个什么境界呢", "to": "何须还再论一个什么修行，再论一个什么境界呢", "priority": 70, "category": "其他"},
    {"from": "再弄一个什么修行", "to": "再论一个什么修行", "priority": 70, "category": "其他"},
    {"from": "再弄一个什么境界", "to": "再论一个什么境界", "priority": 70, "category": "其他"},
    {"from": "什么可问的", "to": "什么可论的", "priority": 70, "category": "其他", "warning": "仅在'还有什么可论的'语境"},
    {"from": "还有什么可问的呢即使言语道断", "to": "还有什么可论的呢？只是言语道断", "priority": 70, "category": "其他"},
    {"from": "心行出面", "to": "心行处灭", "priority": 70, "category": "禅宗术语"},  # already?

    # ─── P70 销遥 → 逍遥 ───
    {"from": "销遥", "to": "逍遥", "priority": 70, "category": "禅宗术语"},
    {"from": "这一份逍遥", "to": "这一份逍遥", "priority": 70, "category": "禅宗术语"},  # no-op
    {"from": "去世界的享乐", "to": "去世间享乐", "priority": 70, "category": "禅宗术语"},
    {"from": "世界的享乐", "to": "世间享乐", "priority": 70, "category": "禅宗术语", "warning": "仅在'游山玩水去世间享乐'语境"},

    # ─── P70 标点/结构 ───
    {"from": "不是自相矛盾么", "to": "不是自相矛盾了吗", "priority": 70, "category": "其他", "warning": "ASR 漏'了吗'，需补"},
    {"from": "自相矛盾了么", "to": "自相矛盾了吗", "priority": 70, "category": "其他"},

    # ─── P70 不曾说过 ───
    {"from": "我说法四十九年不成说过", "to": "我说法四十九年，不曾说过", "priority": 70, "category": "经文整句"},
    {"from": "四十九年不成说过", "to": "四十九年，不曾说过", "priority": 70, "category": "经文整句"},
    {"from": "不成说过一个字", "to": "不曾说过一个字", "priority": 70, "category": "经文整句"},
    {"from": "他也只是写言语", "to": "他也只是闲言语", "priority": 70, "category": "禅宗术语"},
    {"from": "若把这些写言语", "to": "若把这些闲言语", "priority": 70, "category": "禅宗术语"},
    {"from": "写言语", "to": "闲言语", "priority": 70, "category": "禅宗术语", "warning": "仅在'祖师只是闲言语'语境"},

    # ─── P70 真心 / 真法 ───
    {"from": "声音和响动去当做了永恒的自信", "to": "声音和响动当作了永恒的自性", "priority": 70, "category": "心性见知"},

    # ─── P70 闻声接过 ───
    {"from": "闻声接过", "to": "闻声即过", "priority": 70, "category": "禅宗术语"},

    # ─── P70 闲闲的荡荡的 ───
    {"from": "闲闲的淡淡的", "to": "闲闲的荡荡的", "priority": 70, "category": "其他"},
    {"from": "淡淡的只是饥来吃饭", "to": "荡荡的只是饥来吃饭", "priority": 70, "category": "其他"},  # may be already
    {"from": "淡淡的", "to": "荡荡的", "priority": 70, "category": "其他", "warning": "仅在'闲闲的荡荡的'语境，日常'淡淡的'不可替换"},

    # ─── P70 真心无体 ───
    {"from": "真心无体无所不在", "to": "祖师说，\"真心无体，无所不在\"", "priority": 70, "category": "禅宗术语"},

    # ─── P70 在水里面/上面 ───
    {"from": "这就好比在水里面的波浪", "to": "这就好比在水上面的波浪", "priority": 70, "category": "禅宗术语"},
    {"from": "波浪不就是谁吗", "to": "波浪不就是水吗", "priority": 70, "category": "禅宗术语"},
    {"from": "波浪与这个谁", "to": "波浪与这个水", "priority": 70, "category": "禅宗术语"},
    {"from": "不就是谁吗", "to": "不就是水吗", "priority": 70, "category": "禅宗术语", "warning": "仅在'波浪不就是水吗'语境"},
    {"from": "与这个谁", "to": "与这个水", "priority": 70, "category": "禅宗术语", "warning": "仅在'波浪与这个水什么关系'语境"},

    # ─── P70 一念回光 ───
    {"from": "不攀佛不执着法不依身", "to": "不攀佛、不执着法、不依僧", "priority": 70, "category": "心性见知"},
    {"from": "本来心外无佛心外无法心外吾身", "to": "本来心外无佛，心外无法，心外无僧", "priority": 70, "category": "心性见知"},
    {"from": "心外吾身", "to": "心外无僧", "priority": 70, "category": "心性见知"},
    {"from": "不拜佛不执着法不依身", "to": "不攀佛，不执着法，不依僧", "priority": 70, "category": "心性见知"},

    # ─── P70 离开了本心立刻 ───
    {"from": "那就早已经离开了本心立刻了自信", "to": "那早已经离开了本心，离开了自性", "priority": 70, "category": "心性见知"},

    # ─── P70 求一个放下 ───
    {"from": "求一个放下那还是没有放下", "to": "求一个\"放下\"，那还是没有放下", "priority": 70, "category": "心性见知"},
    {"from": "你放下也别榨取", "to": "连放下也别抓取", "priority": 70, "category": "心性见知"},
    {"from": "也别榨取", "to": "也别抓取", "priority": 70, "category": "心性见知", "warning": "仅在'连放下也别抓取'语境"},

    # ─── P70 这就是本来 ───
    {"from": "这就是本来", "to": "这就是本来", "priority": 70, "category": "其他"},  # no-op

    # ─── P70 法成 / 法尘 (已有) + 法见/法界 ───
    {"from": "心里头不着一个法界", "to": "心里头不着一个法见", "priority": 70, "category": "心性见知"},
    {"from": "不着一个法界", "to": "不着一个法见", "priority": 70, "category": "心性见知", "warning": "仅在'不着一个法见'语境"},
    {"from": "捆绑和束缚我们自性的一个绳索", "to": "捆绑和束缚我们自性的一个绳索", "priority": 70, "category": "心性见知"},  # no-op

    # ─── P70 不是事 ───
    {"from": "祖师说不着法求他也不是事", "to": "祖师说\"不著法求\"，也不是", "priority": 70, "category": "经文整句"},
    {"from": "他也不是事", "to": "他也不是", "priority": 70, "category": "经文整句", "warning": "仅在'也不是说不读经'语境"},
    {"from": "也不是事就叫", "to": "也不是叫", "priority": 70, "category": "经文整句"},

    # ─── P70 神明 / 神灵 ───
    {"from": "当成一个高高在上的一个神灵", "to": "当成一个高高在上的神明", "priority": 70, "category": "禅宗术语"},
    {"from": "高高在上的一个神灵", "to": "高高在上的神明", "priority": 70, "category": "禅宗术语"},

    # ─── P70 在执着于外向/外相 ───
    {"from": "在执着于外向", "to": "是执着于外相", "priority": 70, "category": "心性见知"},
    {"from": "都是妄想在执着于外向", "to": "都是妄想，是执着于外相", "priority": 70, "category": "心性见知"},

    # ─── P70 凡是迷佛 ───
    {"from": "向外求佛凡是迷佛不向外求", "to": "向外求佛便是迷佛；不向外求", "priority": 70, "category": "心性见知"},
    {"from": "凡是迷佛", "to": "便是迷佛", "priority": 70, "category": "心性见知", "warning": "仅在'向外求佛便是迷佛'语境"},

    # ─── P70 无外在妄想自佛 ───
    {"from": "无外在妄想自佛", "to": "无外在妄想之佛", "priority": 70, "category": "心性见知"},
    {"from": "无外在妄想", "to": "无外在妄想之", "priority": 70, "category": "心性见知"},

    # ─── P70 中文 / 宗门 ───
    {"from": "翻译成宗门的话", "to": "翻译成中文的话", "priority": 70, "category": "其他", "warning": "L7 ASR'宗门'误识为'中文'，需替回"},
    # 注：实际上 v6.0 把'中文'换成'宗门'，这是反向

    # ─── P70 在宗门 / 中门 ───
    {"from": "在中门指示中文里面", "to": "在宗门里面", "priority": 70, "category": "禅宗术语"},
    {"from": "中门指示中文里面", "to": "宗门里面", "priority": 70, "category": "禅宗术语"},
    {"from": "在中门", "to": "在宗门", "priority": 70, "category": "禅宗术语", "warning": "仅在'在宗门里面'语境"},

    # ─── P70 佛法身 ───
    {"from": "佛法身它都是我们", "to": "佛法僧都是我们", "priority": 70, "category": "三身佛"},
    {"from": "里面佛法身", "to": "里面，佛法僧", "priority": 70, "category": "三身佛"},

    # ─── P70 真正的求法 ───
    {"from": "那便是真正的求法若有所求", "to": "那便是真正的求法。若有所求", "priority": 70, "category": "其他"},
    {"from": "那全体皆是福", "to": "那全体皆是佛", "priority": 70, "category": "其他"},
    {"from": "全体皆是福", "to": "全体皆是佛", "priority": 70, "category": "其他", "warning": "仅在'若无所求那全体皆是佛'语境"},

    # ─── P70 凡是有一念 ───
    {"from": "因为有求见苦无求简乐", "to": "因为有求皆苦，无求皆乐", "priority": 70, "category": "禅宗术语"},
    {"from": "有求见苦", "to": "有求皆苦", "priority": 70, "category": "禅宗术语"},
    {"from": "无求简乐", "to": "无求皆乐", "priority": 70, "category": "禅宗术语"},
    {"from": "求见苦", "to": "求皆苦", "priority": 70, "category": "禅宗术语", "warning": "仅在'有求皆苦'语境"},
    {"from": "简乐", "to": "皆乐", "priority": 70, "category": "禅宗术语", "warning": "仅在'无求皆乐'语境"},

    # ─── P70 一念升起来 ───
    {"from": "这一念升起来", "to": "这一念生起来", "priority": 70, "category": "禅宗术语"},
    {"from": "心中若有求这一念升起来", "to": "心中若有\"求\"这一念生起来", "priority": 70, "category": "禅宗术语"},

    # ─── P70 自信就远了 ───
    {"from": "一执着就离自信就远了", "to": "一执着，离自性就远了", "priority": 70, "category": "心性见知"},
    {"from": "离自信就远了", "to": "离自性就远了", "priority": 70, "category": "心性见知"},
    {"from": "离自信", "to": "离自性", "priority": 70, "category": "心性见知", "warning": "仅在'离自性就远了'语境"},

    # ─── P70 是而了 → 舍 ───
    {"from": "有一个众生可是而了", "to": "便有一个众生可舍", "priority": 70, "category": "禅宗术语"},
    {"from": "可是而了", "to": "可舍", "priority": 70, "category": "禅宗术语", "warning": "仅在'有一个众生可舍'语境"},

    # ─── P70 探求 → 攀求 ───
    {"from": "去爱去向外去探求", "to": "总是爱向外去攀求", "priority": 70, "category": "心性见知"},
    {"from": "他总是去爱去向外", "to": "他总是爱向外", "priority": 70, "category": "心性见知"},

    # ─── P70 这么一个缘/圆 ───
    {"from": "攀求佛相的这么一个圆", "to": "攀求佛相的这么一个缘", "priority": 70, "category": "心性见知"},
    {"from": "这么一个圆", "to": "这么一个缘", "priority": 70, "category": "心性见知", "warning": "仅在'攀求佛相的这么一个缘'语境"},

    # ─── P70 心当中去安立 ───
    {"from": "不要在心当中去安立", "to": "不要在心中去安立", "priority": 70, "category": "心性见知"},
    {"from": "心当中去安立", "to": "心中去安立", "priority": 70, "category": "心性见知"},

    # ─── P70 真如自性 ───
    {"from": "诸如自信他就会被", "to": "真如自性，就会被", "priority": 70, "category": "心性见知"},
    {"from": "诸如自信", "to": "真如自性", "priority": 70, "category": "心性见知", "warning": "仅在'诸如自性→真如自性'语境"},

    # ─── P70 把它们当作究竟的宝贝 ───
    {"from": "概念名下", "to": "概念、名相", "priority": 70, "category": "心性见知", "warning": "仅在'文字概念名相'语境"},
    {"from": "名下当这两个宝贝", "to": "名相当成宝贝", "priority": 70, "category": "心性见知"},
    {"from": "当这两个宝贝", "to": "当成宝贝", "priority": 70, "category": "心性见知"},
    {"from": "把它当作究竟的宝贝", "to": "把它们当作究竟的宝贝", "priority": 70, "category": "心性见知"},

    # ─── P70 凡是 → 凡是/反而 ───
    {"from": "了反而是向外", "to": "凡是向外", "priority": 70, "category": "其他", "warning": "仅在'凡是向外有求'语境"},
    {"from": "去学的法门了反而", "to": "去学一个法门。凡", "priority": 70, "category": "其他"},

    # ─── P70 在心外求香 ───
    {"from": "在心外求香", "to": "在心外求相", "priority": 70, "category": "心性见知"},
    {"from": "在心外在找安心", "to": "在心外找安心", "priority": 70, "category": "心性见知"},

    # ─── P70 身宝 / 僧宝 ───
    {"from": "真正的身宝", "to": "真正的僧宝", "priority": 70, "category": "心性见知"},
    {"from": "真正的身宝他不在佛堂里", "to": "真正的僧宝，他不在佛堂里", "priority": 70, "category": "心性见知"},

    # ─── P70 清静无染 ───
    {"from": "他就在自信的清静无染之处", "to": "他就在自性的清净无染之处", "priority": 70, "category": "心性见知"},
    {"from": "自信的清静无染", "to": "自性的清净无染", "priority": 70, "category": "心性见知"},
    {"from": "清静无染", "to": "清净无染", "priority": 70, "category": "心性见知"},

    # ─── P70 不要把心寄托 ───
    {"from": "祖师则是叫我们", "to": "祖师只是叫我们", "priority": 70, "category": "祖师名", "warning": "仅在'祖师只是叫我们'语境"},

    # ─── P70 多余的句 ───
    {"from": "心中又多长出来一个流", "to": "心中又多长出来的一个瘤", "priority": 70, "category": "禅宗术语"},
    {"from": "又多长出来一个流", "to": "又多长出来一个瘤", "priority": 70, "category": "禅宗术语"},
    {"from": "一个流就是说佛", "to": "一个瘤。祖师说，\"佛", "priority": 70, "category": "禅宗术语"},

    # ─── P70 这一份逍遥 ───
    {"from": "这一份逍遥他也", "to": "这一份逍遥，也", "priority": 70, "category": "禅宗术语"},

    # ─── P70 本质圆满 / 本自圆满 ───
    {"from": "因为本质圆满自在", "to": "因为本自圆满自在", "priority": 70, "category": "心性见知"},
    {"from": "本质圆满", "to": "本自圆满", "priority": 70, "category": "心性见知", "warning": "仅在'本自圆满自在'语境"},
    {"from": "是法无拘束", "to": "法无拘束", "priority": 70, "category": "其他"},

    # ─── P70 自心显现 ───
    {"from": "都是我们自心显现的一个像", "to": "都是我们自心显现的一个相", "priority": 70, "category": "心性见知"},

    # ─── P70 修得越是 ───
    {"from": "他们仿佛修得越是很尽情", "to": "他们仿佛修得越是很精进", "priority": 70, "category": "禅宗术语"},  # already?
    {"from": "也许他们的职责", "to": "也许他们的执着", "priority": 70, "category": "心性见知"},
    {"from": "他们的职责", "to": "他们的执着", "priority": 70, "category": "心性见知", "warning": "仅在'修得越精进执着越深'语境"},

    # ─── P70 法界 → 法见 (修法语境) ───
    {"from": "这个法界恰恰正是", "to": "这个法见恰恰正是", "priority": 70, "category": "心性见知"},

    # ─── P70 一味毒药 ───
    {"from": "你们住在法的一个概念里那就是一味毒药", "to": "你们着在法的概念里，那就是一味毒药", "priority": 70, "category": "禅宗术语"},
    {"from": "概念里那就是一味毒药", "to": "概念里，那就是一味毒药", "priority": 70, "category": "禅宗术语"},

    # ─── P70 善知识同行/同修 ───
    {"from": "与善知识同行吉祥如意", "to": "善知识同修，吉祥如意", "priority": 70, "category": "欢迎"},
    {"from": "与善知识同行", "to": "善知识同修", "priority": 70, "category": "欢迎"},

    # ─── P70 我们今天先学习到这里 ───
    {"from": "好我们今天先学习到这里与善知识", "to": "好，我们今天先学习到这里。善知识", "priority": 70, "category": "欢迎"},

    # ─── P70 心中本来无相 (强化) ───
    {"from": "心中本来无相的诸如自信", "to": "心中本来无相的真如自性", "priority": 70, "category": "心性见知"},
]

# 去重 / 去 no-op
_seen = set()
_uniq = []
for r in NEW_RULES:
    if r['from'] == r['to']:
        continue
    if r['from'] in _seen:
        continue
    _seen.add(r['from'])
    _uniq.append(r)
NEW_RULES = _uniq


def main():
    dict_data = json.loads(DICT_PATH.read_text(encoding='utf-8'))

    # ── 删除误伤规则 ──
    before_count = len(dict_data['rules'])
    dict_data['rules'] = [
        r for r in dict_data['rules']
        if r['from'] not in RULES_TO_DELETE
    ]
    deleted = before_count - len(dict_data['rules'])

    # ── 合并新规则 ──
    existing = {r['from'] for r in dict_data['rules']}
    added = 0
    skipped = 0
    for r in NEW_RULES:
        if r['from'] in existing:
            skipped += 1
            continue
        dict_data['rules'].append(r)
        existing.add(r['from'])
        added += 1

    # ── 更新 meta ──
    dict_data['meta']['version'] = '6.1'
    dict_data['meta']['date'] = '2026-05-25'
    dict_data['meta']['total_entries'] = len(dict_data['rules'])
    dict_data['meta']['changelog'].append({
        "version": "6.1",
        "date": "2026-05-25",
        "note": (
            f"L7《宛陵录》全量回归学习 v2 — 删除 {deleted} 条 P30 误伤规则 "
            f"(一个→的/这是→即使/直接→知见/主→祖\"等)，新增 {added} 条 L7 暴露的精准规则。"
            "覆盖：付此心法时/法法何曾法/心经无智亦无得/拈花示众大迦叶破颜微笑/认影为身/执相为实/"
            "实无一法可得名坐道场/不起诸见/唤作空如来藏/六祖坛经本来无一物/逍遥何所论/野鹤/姑且/尘埃/见若无住。"
        )
    })

    DICT_PATH.write_text(
        json.dumps(dict_data, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )
    print(f"✓ 词典已升级到 v{dict_data['meta']['version']}")
    print(f"  删除误伤：{deleted} 条")
    print(f"  新增规则：{added} 条（跳过 {skipped} 条已存在）")
    print(f"  总规则数：{dict_data['meta']['total_entries']}")

if __name__ == '__main__':
    main()

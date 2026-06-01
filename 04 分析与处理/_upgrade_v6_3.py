#!/usr/bin/env python3
"""
词典升级 v6.2.1 → v6.3 — L8《宛陵录》全量回流（强化学习）

L8 覆盖底本【问 8 本来无一物】【问 9 何者是佛 / 即心是佛】
【问 9-续 祖师西来唯传心佛】【问 9-续 2 十方诸佛出世 / 拈花迦叶 / 无为法门 / 心如木石】。

L8 是全新底本段落，v6.2.1 自动校对仅触发 69 次、相似度 81.36%。
本次从精校稿（粗体经文为真值）回流 L8 暴露的高置信错误对。

安全机制：
  - 预检：仅收录 `from` 确实出现在 L8 原始 ASR 中的规则（保证规则会命中真实文本）
  - 短词/通用词带 warning，由人工复核
  - 升级后必跑 L1-8 全量回归（看相似度，不看次数）
"""
import json, re
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'
L8_ASR = ROOT / '02 语音稿' / '黄檗祖师_宛陵录_8_语音稿.txt'

# 待删除的误伤规则（本次无）
RULES_TO_DELETE = []

# 引号统一用中文弯引号 “ ” ，与精校稿一致
NEW_RULES = [
    # ══════════ 问 8 · 本来无一物 ══════════
    {"from": "扇子十筒秀", "to": "善知识同修", "priority": 85, "category": "欢迎"},
    {"from": "落在了空间里了", "to": "落在了空见里", "priority": 85, "category": "经文整句"},
    {"from": "当是一个武士", "to": "当说一个“无”时", "priority": 85, "category": "经文整句"},
    {"from": "一个五字在心上", "to": "一个“无”字在心上", "priority": 85, "category": "经文整句"},
    {"from": "留住大师的本来无一物", "to": "六祖大师的“本来无一物”", "priority": 90, "category": "公案专名"},
    {"from": "6座大师说的本来无一物", "to": "六祖大师说的“本来无一物”", "priority": 90, "category": "公案专名"},
    {"from": "留住大师", "to": "六祖大师", "priority": 85, "category": "公案专名"},
    {"from": "6座大师", "to": "六祖大师", "priority": 85, "category": "公案专名"},
    {"from": "他是既要离这个无字", "to": "是要连这个“无”字", "priority": 85, "category": "经文整句"},
    {"from": "在直着这个无这个字", "to": "在执着“无”这个字", "priority": 85, "category": "经文整句"},
    {"from": "那么这个直着有这个字", "to": "那跟执着“有”这个字", "priority": 85, "category": "经文整句"},
    {"from": "在驴背上在找驴", "to": "在驴背找驴", "priority": 85, "category": "经文整句"},
    {"from": "在水中在捞月", "to": "在水中捞月", "priority": 85, "category": "经文整句"},
    {"from": "确定的一个项", "to": "确定的相", "priority": 70, "category": "经文整句", "warning": "仅在“寻求一个确定的相”语境"},
    {"from": "这一眼望星", "to": "这一念妄心", "priority": 85, "category": "经文整句"},
    {"from": "停在自己的这个无一物上", "to": "停在知解的“无一物”上", "priority": 85, "category": "经文整句"},
    {"from": "指责一个有", "to": "执着一个有", "priority": 85, "category": "心性见知"},
    {"from": "去指着一个空", "to": "去执着一个空", "priority": 85, "category": "心性见知"},
    {"from": "无异不是菩提无是处", "to": "无亦不是，菩提无是处", "priority": 95, "category": "经文整句"},
    {"from": "亦无无知见", "to": "亦无无知解", "priority": 85, "category": "经文整句"},
    {"from": "主持就直接呵斥道", "to": "祖师直接呵斥道", "priority": 85, "category": "祖师名"},
    {"from": "呵斥道吾也不是", "to": "呵斥道：无亦不是", "priority": 85, "category": "经文整句"},
    {"from": "扎了一个空的这个像", "to": "抓了一个空的相", "priority": 85, "category": "心性见知"},
    {"from": "却执着无畏的这种境界", "to": "去执着无物的这种境界", "priority": 85, "category": "心性见知"},
    {"from": "意识里那个污", "to": "意识里的“无”", "priority": 85, "category": "心性见知"},
    {"from": "这不是在真正放下之中", "to": "这不是真正放下了执着", "priority": 85, "category": "心性见知"},
    {"from": "在无雾之中", "to": "在无物之中", "priority": 85, "category": "经文整句"},
    {"from": "有个无的一种借鉴", "to": "有个“无”的一种见解", "priority": 85, "category": "经文整句"},
    {"from": "自信本性它从来不是一个有", "to": "自性本心，从来不是一个有", "priority": 90, "category": "心性见知"},
    {"from": "既然对于油要舍掉", "to": "既然对“有”要舍掉", "priority": 85, "category": "经文整句"},
    {"from": "那么这个无也不能够制作", "to": "那么这个“无”也同样不能执着", "priority": 85, "category": "经文整句"},
    {"from": "再执着空无与职责万事万物", "to": "执着空无与执着万事万物", "priority": 85, "category": "心性见知"},
    {"from": "那多于自信不能够相应", "to": "那都与自性不能够相应", "priority": 85, "category": "心性见知"},
    {"from": "因为菩提无处", "to": "因为菩提无是处", "priority": 85, "category": "经文整句"},
    {"from": "没有在专职一个定论", "to": "是没有专指一个定论", "priority": 85, "category": "经文整句"},
    {"from": "又落在一种四处上了", "to": "又落在一种“是处”上了", "priority": 85, "category": "经文整句"},
    {"from": "哪怕这是否定的这种形式", "to": "哪怕只是否定的形式", "priority": 85, "category": "心性见知"},
    {"from": "都是一种自己都是与真信不能够相应", "to": "都是一种知解，都是与真性不能够相应", "priority": 90, "category": "心性见知"},
    {"from": "菩提它就是一种觉醒它是自信他是佛性", "to": "菩提即是一种觉性，是自性，是佛性", "priority": 90, "category": "心性见知"},
    {"from": "菩提法佛所说", "to": "菩提无处所", "priority": 85, "category": "经文整句"},
    {"from": "他只是现在的当下的无助的", "to": "它只是现前的、当下的、无住的", "priority": 90, "category": "心性见知"},
    {"from": "又立了一个法城", "to": "又立了一个法尘", "priority": 85, "category": "经文整句"},
    {"from": "可以安利", "to": "可以安立", "priority": 70, "category": "其他", "warning": "L8 ASR“安立”被识为“安利”"},
    {"from": "可以去揣摩的", "to": "可以去琢磨的", "priority": 85, "category": "心性见知"},
    {"from": "我懂空心了我误导无心了", "to": "“我懂空性了”“我悟到无心了”", "priority": 90, "category": "心性见知"},
    {"from": "只要有这样一年的之前", "to": "只要有这样一念的知解", "priority": 85, "category": "心性见知"},
    {"from": "断灭的玩空", "to": "断灭顽空", "priority": 85, "category": "心性见知"},
    {"from": "本心它离一切之间的分别", "to": "本心，离一切知见的分别", "priority": 90, "category": "经文整句"},
    {"from": "这样是明师菩提", "to": "这样即名是菩提", "priority": 85, "category": "经文整句"},
    {"from": "破除我们的职责一个由", "to": "破除我们对“有”的执着", "priority": 85, "category": "经文整句"},
    {"from": "我也不是本性是理非理智理解不利一下不成一念那才是菩提没问题",
     "to": "无也不是。本心，离是离非、离知离见，不立一相、不存一念，那才是菩提本体", "priority": 95, "category": "经文整句"},

    # ══════════ 问 9 · 何者是佛 / 即心是佛 ══════════
    {"from": "就在自己的怀里", "to": "就在自家的怀里", "priority": 70, "category": "其他"},
    {"from": "茹心是佛", "to": "汝心是佛", "priority": 90, "category": "经文整句"},
    {"from": "心佛不易故云即心是佛", "to": "心佛不异，故云即心是佛", "priority": 90, "category": "经文整句"},
    {"from": "远方的圣证", "to": "远方的圣尊", "priority": 85, "category": "经文整句"},
    {"from": "能能绝能知能了", "to": "能觉、能知、能了", "priority": 90, "category": "经文整句"},
    {"from": "这个本心本来诫命是福", "to": "的本心，本来即名是佛", "priority": 90, "category": "经文整句"},
    {"from": "一种作用就是本性", "to": "一种作用，即是本心", "priority": 85, "category": "心性见知"},
    {"from": "这个能觉得题就是性心就是佛", "to": "这个能觉的体就是心，心就是佛", "priority": 90, "category": "经文整句"},
    {"from": "舍弃自信向外刀", "to": "舍弃自心，向外", "priority": 85, "category": "心性见知"},
    {"from": "这个极心是佛他不是说", "to": "这个“即心是佛”，不是", "priority": 90, "category": "经文整句"},
    {"from": "让我们谜在这个缝隙迷在这个分析和意识的心是佛的这一种自己上的",
     "to": "让我们迷在这个“心是佛”的意识分析与知解上的", "priority": 95, "category": "心性见知"},
    {"from": "那个石像是没有丝毫的", "to": "那个实相没有丝毫的", "priority": 85, "category": "心性见知"},
    {"from": "这个决心是否", "to": "即心是佛", "priority": 85, "category": "经文整句"},
    {"from": "若理喻昕就是李煜", "to": "若离于心，就是离于", "priority": 90, "category": "经文整句"},
    {"from": "见闻觉知的新的作用", "to": "见闻觉知的心的作用", "priority": 85, "category": "心性见知"},
    {"from": "那就没有福可得", "to": "那就无佛可得", "priority": 85, "category": "经文整句"},
    {"from": "32项净土庄严", "to": "三十二相、净土庄严", "priority": 90, "category": "经文整句"},
    {"from": "这都是我们这一心所想", "to": "都是我们这一心所现", "priority": 85, "category": "经文整句"},
    {"from": "骑驴在迷离头上在哀愁", "to": "骑驴觅驴、头上安头", "priority": 90, "category": "经文整句"},
    {"from": "这是我们迷了这是我们众生在迷", "to": "只是我们迷了，只是我们众生在迷", "priority": 90, "category": "心性见知"},
    {"from": "忍者为此向外去吃球", "to": "认贼为子，向外执求", "priority": 90, "category": "经文整句"},
    {"from": "这个心不加羞涩也不用造作", "to": "这颗心，不假修饰、不用造作", "priority": 90, "category": "心性见知"},
    {"from": "便又堕落到众生界当中去掉", "to": "便又堕入到众生见", "priority": 90, "category": "经文整句"},
    {"from": "便又堕落到反复见了", "to": "便又堕入凡夫见", "priority": 85, "category": "经文整句"},
    {"from": "故代莫其心佛之先前但有佛想", "to": "故：但莫起心，佛自现前。但有佛想", "priority": 95, "category": "经文整句"},
    {"from": "都是在世间上在网页", "to": "都是在知见上起妄念", "priority": 90, "category": "经文整句"},
    {"from": "若自心是佛祖师", "to": "若自心是佛，祖师", "priority": 85, "category": "经文整句"},
    {"from": "世界人他的吸气时他总是会在向外去求法", "to": "世间人的习气总是向外求法", "priority": 90, "category": "心性见知"},
    {"from": "他究竟得了什么法律传承", "to": "究竟得了什么法力、可以传承", "priority": 85, "category": "经文整句"},
    {"from": "所以这个学生他就问注释他说", "to": "这个学人就问祖师：", "priority": 90, "category": "祖师名"},
    {"from": "作为学生他问的话", "to": "这位学人问的话，是", "priority": 85, "category": "其他"},
    {"from": "传到他的学生当中去", "to": "传给学人当中去", "priority": 85, "category": "其他"},
    {"from": "这位学生在问的是一种有效的传授", "to": "这位学人问的是一种有相的传授", "priority": 90, "category": "其他"},
    {"from": "只知汝等心本来是佛", "to": "直指汝等心本来是佛", "priority": 90, "category": "经文整句"},
    {"from": "信心不易故名为主", "to": "心心不异，故名为祖", "priority": 90, "category": "经文整句"},
    {"from": "解邓超3乘1切诸位", "to": "即顿超三乘一切诸位", "priority": 90, "category": "经文整句"},
    {"from": "本来是佛不加修成", "to": "本来是佛，不假修成", "priority": 85, "category": "经文整句"},
    {"from": "韦传是一心腹一个心付", "to": "唯传此一心佛", "priority": 90, "category": "经文整句"},
    {"from": "传是不是传个信佛也不是在叫我们", "to": "不是传一个心佛，也不是在教我们", "priority": 90, "category": "经文整句"},
    {"from": "摘下来射到我们手里", "to": "摘下来塞到我们手里", "priority": 85, "category": "禅宗术语"},
    {"from": "把他的福昕提给我们", "to": "把他的佛心提给我们", "priority": 85, "category": "禅宗术语"},
    {"from": "最干脆的典型告诉我们", "to": "最干脆的点醒，告诉我们", "priority": 85, "category": "禅宗术语"},
    {"from": "能念能忘起心动念", "to": "能念、能妄，起心动念", "priority": 85, "category": "经文整句"},
    {"from": "它就在我们自己先前的一念当中", "to": "就在我们自己现前的一念当中", "priority": 85, "category": "心性见知"},
    {"from": "也不是我们去拜佛才是的", "to": "不是拜佛才是的", "priority": 85, "category": "心性见知"},
    {"from": "也不是我们在葡萄里静坐时间坐长了才是的", "to": "不是在蒲团长久静坐才是的", "priority": 90, "category": "心性见知"},
    {"from": "他是从有史以来", "to": "是从无始以来", "priority": 85, "category": "心性见知"},
    {"from": "从未友臣一刻", "to": "从未曾有一刻", "priority": 85, "category": "心性见知"},
    {"from": "他不是果所以祖师西来", "to": "不是过！所以祖师西来", "priority": 85, "category": "心性见知"},
    {"from": "告诉我们朋友的佛不需要外求", "to": "告诉我们：本有的佛不需要外求", "priority": 90, "category": "心性见知"},
    {"from": "本心不是祖师才给我们的", "to": "本心不是祖师传给我们的", "priority": 85, "category": "心性见知"},
    {"from": "一体不2孤名幸福", "to": "一体不二，故名心佛", "priority": 90, "category": "经文整句"},
    {"from": "星星不易孤名为主", "to": "心心不异，故名为祖", "priority": 90, "category": "经文整句"},
    {"from": "如是他一刀斩断了千古的一切", "to": "祖师一刀斩断千古疑情", "priority": 90, "category": "经文整句"},
    {"from": "是名为祖师", "to": "即名为祖师", "priority": 70, "category": "祖师名"},
    {"from": "什么叫心性不易呢", "to": "什么叫“心心不异”呢", "priority": 90, "category": "经文整句"},
    {"from": "也包括你我的本性体型完全一样", "to": "你我的本心，体性完全一样", "priority": 90, "category": "心性见知"},
    {"from": "佛心主心", "to": "佛心、祖心", "priority": 85, "category": "经文整句"},
    {"from": "同是一个真的自信", "to": "同是一个真自性", "priority": 85, "category": "心性见知"},
    {"from": "不分高低也不分繁盛也不分古今", "to": "不分高低、不分凡圣、不分古今", "priority": 90, "category": "经文整句"},
    {"from": "包括于你我的心525比", "to": "包括与你我的这一念心，无二无别", "priority": 90, "category": "经文整句"},
    {"from": "所有的心都是一个姓没有两个姓", "to": "所有的心，皆是一心，没有二心", "priority": 90, "category": "经文整句"},
    {"from": "但是这一个心也非石油", "to": "但这一心也非实有", "priority": 85, "category": "经文整句"},
    {"from": "所以财中他只是说以心应心", "to": "所以，禅宗说“以心印心”", "priority": 90, "category": "经文整句"},
    {"from": "就是因这个不易", "to": "就是印这个“不异”", "priority": 85, "category": "经文整句"},
    {"from": "只是这个心他不曾毅别过", "to": "这个心，不曾异别", "priority": 85, "category": "经文整句"},
    {"from": "见得这个不易那么名为主事", "to": "见得这个“不异”，即名为祖师", "priority": 90, "category": "经文整句"},
    {"from": "他也不是地位有多少珍贵", "to": "不是地位有多珍贵", "priority": 85, "category": "祖师名"},
    {"from": "只是卿正清借了本心", "to": "只是亲证、亲见了本心", "priority": 90, "category": "经文整句"},
    {"from": "又能够直接治他人之本性", "to": "又能直指他人之本心", "priority": 85, "category": "经文整句"},
    {"from": "这名字为做", "to": "则名之为祖", "priority": 85, "category": "祖师名"},
    {"from": "即登场3乘1切诸位", "to": "即顿超三乘一切诸位", "priority": 90, "category": "经文整句"},
    {"from": "作为佛教声闻乘", "to": "佛讲声闻乘", "priority": 85, "category": "经文整句"},
    {"from": "乃至色杏色住是为相这些结尾", "to": "乃至十信、十住、十回向这些阶位", "priority": 90, "category": "经文整句"},
    {"from": "那都是佛为了不信自信的人", "to": "都是佛为了不信自心的人", "priority": 85, "category": "经文整句"},
    {"from": "能够植入信弱的话", "to": "能够直入性地", "priority": 85, "category": "经文整句"},
    {"from": "能够见到自信能够见到自心本佛", "to": "能够见到自性、能够见到自心本佛", "priority": 85, "category": "经文整句"},
    {"from": "那么那些结尾它就像空话一样本不存在", "to": "那些阶位便如空花一样，本不存在", "priority": 90, "category": "经文整句"},
    {"from": "认得自信本来是佛", "to": "认得自心本来是佛", "priority": 85, "category": "心性见知"},
    {"from": "就一步跨进了", "to": "就一步跨尽", "priority": 85, "category": "经文整句"},
    {"from": "就是他在否定三层的叫法", "to": "祖师在否定三乘教法", "priority": 90, "category": "经文整句"},
    {"from": "本来就没有阶梯可得无解可进", "to": "本来就无阶梯可登、无阶位可进", "priority": 90, "category": "经文整句"},
    {"from": "因为侍卫都是个妄想", "to": "因为次位皆是妄想", "priority": 90, "category": "经文整句"},
    {"from": "自心他本无位次繁盛本来就没有差别", "to": "自心本无位次，凡圣本来没有差别", "priority": 90, "category": "经文整句"},
    {"from": "它的金姓不改", "to": "它的金性不会改", "priority": 85, "category": "禅宗术语"},
    {"from": "就像镜面当中门窗那个灰尘", "to": "就像镜面蒙了灰尘", "priority": 90, "category": "禅宗术语"},
    {"from": "这个镜的光不是作为修", "to": "镜的光不会失。所谓修", "priority": 90, "category": "禅宗术语"},
    {"from": "他只是去望而已而不是去噪真", "to": "只是去妄而已，而不是去造真", "priority": 90, "category": "禅宗术语"},
    {"from": "太阳也没消失", "to": "太阳也不曾消失", "priority": 85, "category": "禅宗术语"},
    {"from": "我们的自信它本来也是圆满", "to": "我们的自性本来也是圆满", "priority": 85, "category": "心性见知"},
    {"from": "他只是被堪称是杂念妄想", "to": "只是被贪嗔痴、杂念妄想", "priority": 90, "category": "经文整句"},
    {"from": "才觉得自己是一个反复", "to": "才觉得自己是凡夫", "priority": 85, "category": "心性见知"},
    {"from": "所以修行他这是除密", "to": "所以，修行只是除迷", "priority": 85, "category": "心性见知"},
    {"from": "所以修行他这是除米", "to": "修行只是除迷", "priority": 85, "category": "心性见知"},
    {"from": "因为自信和本佛不增不减", "to": "因为自性本佛，不增不减", "priority": 85, "category": "心性见知"},
    {"from": "如果我们有职责我要修成一个佛", "to": "如果，我们执着“我要修成一个佛”", "priority": 90, "category": "心性见知"},
    {"from": "有这样一年新的话那早就已经落在了妄想里了", "to": "这一念，心早已落在妄想里", "priority": 90, "category": "心性见知"},
    {"from": "迷者轮转法佛", "to": "迷，则轮转凡夫", "priority": 85, "category": "经文整句"},

    # ══════════ 问 9-续 2 · 十方诸佛 / 拈花迦叶 / 无为法门 / 心如木石 ══════════
    {"from": "所以这位学者他听了祖师讲了前面讲了这些话以后", "to": "所以这位学人，他听了祖师讲了前面这些话以后", "priority": 90, "category": "其他"},
    {"from": "那么现代诸佛他出世到底在讲什么法呢", "to": "那么历代诸佛出世，到底在讲什么法呢", "priority": 90, "category": "经文整句"},
    {"from": "这个时候主持就直接点破", "to": "这时候，祖师就直接点破", "priority": 90, "category": "祖师名"},
    {"from": "十方诸佛千金万认", "to": "十方诸佛，千经万论", "priority": 90, "category": "经文整句"},
    {"from": "八相成道合起来这是一个法", "to": "八相成道，合起来只说一个法", "priority": 90, "category": "经文整句"},
    {"from": "他们说三层教无数的方法", "to": "他们说三乘教、无数方法", "priority": 85, "category": "经文整句"},
    {"from": "84000法门", "to": "八万四千法门", "priority": 85, "category": "经文整句"},
    {"from": "最后都逃逃归于这个一心上", "to": "最后都导归于一心", "priority": 90, "category": "经文整句"},
    {"from": "我们有人他们也总是倒柜极弱", "to": "我们有人也总说导归极乐", "priority": 90, "category": "经文整句"},
    {"from": "那就是理性理性以外没有结果", "to": "极乐就是一心，离心以外没有极乐", "priority": 90, "category": "经文整句"},
    {"from": "把节日当成一个地方去向往", "to": "把极乐当成一个地方去向往", "priority": 85, "category": "经文整句"},
    {"from": "我就当成一个这种境界", "to": "或者当成一种境界", "priority": 85, "category": "其他"},
    {"from": "为什么带有方式它都是种妄想", "to": "为什么呢？但有方所，都是妄想", "priority": 90, "category": "经文整句"},
    {"from": "种种的比喻演说", "to": "种种的譬喻演说", "priority": 85, "category": "经文整句"},
    {"from": "在联赛会上", "to": "在灵山会上", "priority": 90, "category": "公案专名"},
    {"from": "当时八万大众都茫然都开始撒料唯有释迦真主大家是唯有家世真主也就是大家是他颇也微笑",
     "to": "当时八万大众都茫然不解，唯有大迦叶尊者破颜微笑", "priority": 95, "category": "公案专名"},
    {"from": "付诸于魔佛家世", "to": "付嘱于摩诃迦叶", "priority": 90, "category": "公案专名"},
    {"from": "魔佛家世", "to": "摩诃迦叶", "priority": 85, "category": "公案专名"},
    {"from": "那就是惨重的一个源头", "to": "就是禅宗的源头", "priority": 85, "category": "经文整句"},
    {"from": "在肢解佛陀拈花加石微笑", "to": "知解“佛陀拈花、迦叶微笑”", "priority": 90, "category": "公案专名"},
    {"from": "拈花加石", "to": "拈花、迦叶", "priority": 85, "category": "公案专名"},
    {"from": "是离心意识这种法", "to": "是离心意识的一种法", "priority": 85, "category": "经文整句"},
    {"from": "传的就是当下执念不生不灭的那种默契", "to": "传的只是当下这念不生不灭的默契", "priority": 90, "category": "经文整句"},
    {"from": "大家是她一见到花", "to": "大迦叶一见花", "priority": 85, "category": "公案专名"},
    {"from": "玉佛就心心相印", "to": "与佛就心心相印", "priority": 85, "category": "公案专名"},
    {"from": "所以这尊佛陀他在菩提树下", "to": "所以，自从佛陀菩提树下", "priority": 85, "category": "公案专名"},
    {"from": "在后来的49年", "to": "在后来的四十九年", "priority": 85, "category": "公案专名"},
    {"from": "三章十二部经卷代入三界", "to": "三藏十二部经卷堆积如山", "priority": 90, "category": "典籍"},
    {"from": "留住大师聪明他代", "to": "六祖大师舂米踏碓", "priority": 90, "category": "公案专名"},
    {"from": "祖师生作说法", "to": "祖师升座说法", "priority": 85, "category": "祖师名"},
    {"from": "讲的不只是为指点我们", "to": "讲的都只是为指点我们", "priority": 85, "category": "经文整句"},
    {"from": "胡思乱想的那种忘性", "to": "胡思乱想的妄心", "priority": 85, "category": "心性见知"},
    {"from": "涵盖一切世界出世界", "to": "涵盖一切世间、出世间", "priority": 85, "category": "经文整句"},
    {"from": "释放诸佛的所有的真理", "to": "十方诸佛所有真理", "priority": 90, "category": "经文整句"},
    {"from": "全部是在这一心当中显现出来", "to": "全部都在这一心中显现出来", "priority": 85, "category": "经文整句"},
    {"from": "理了这一心就无佛无法无终生", "to": "离了这一心，就无佛、无法、无众生", "priority": 90, "category": "经文整句"},
    {"from": "让我们去认为自己本有的自信", "to": "让我们去认取自己本有的自性一心", "priority": 90, "category": "心性见知"},
    {"from": "也行在建设时它会随着写下", "to": "在见色时，它会随着显相", "priority": 90, "category": "经文整句"},
    {"from": "在纹身时它会随着应声", "to": "在闻声时，它会随着应声", "priority": 90, "category": "经文整句"},
    {"from": "这个自信它无处不在", "to": "这个自性它无处不遍", "priority": 85, "category": "心性见知"},
    {"from": "净虚空变法界", "to": "尽虚空遍法界", "priority": 90, "category": "经文整句"},
    {"from": "岂是如于言句上解的他", "to": "岂是汝于言句上解得他", "priority": 90, "category": "经文整句"},
    {"from": "也不是于一机一境上见得他", "to": "亦不是于一机一境上见得他", "priority": 85, "category": "经文整句"},
    {"from": "所以就预先先来世一遭", "to": "所以就预先来垂示一招", "priority": 90, "category": "经文整句"},
    {"from": "把这一一心自信去当做一个名词概念", "to": "把这一心、自性，去当作一个名词概念", "priority": 90, "category": "心性见知"},
    {"from": "以为这就是动了心即是佛", "to": "以为这就是懂了“心即是佛”", "priority": 90, "category": "经文整句"},
    {"from": "解得了空字姓字真如的字", "to": "解得了“空”字、“性”字、“真如”的字", "priority": 90, "category": "经文整句"},
    {"from": "没用到了腊月30日阎王老子", "to": "没用！等到了腊月三十、阎王老子", "priority": 90, "category": "典籍"},
    {"from": "无法替党替你去当生死的", "to": "无法替你去挡生死的", "priority": 90, "category": "经文整句"},
    {"from": "所以祖师说这一个新自信他绝不是", "to": "祖师说：这一心、自性，绝不是", "priority": 90, "category": "经文整句"},
    {"from": "靠读经文扣字句去琢磨道理", "to": "靠读经文、抠字句、去琢磨道理", "priority": 85, "category": "经文整句"},
    {"from": "翻遍千金万仞啊", "to": "翻遍千经万论", "priority": 90, "category": "典籍"},
    {"from": "分析彩礼龚爱就是能够说的头头是道", "to": "分析禅理公案，即使能够说得头头是道", "priority": 90, "category": "典籍"},
    {"from": "与本性再不上半点别", "to": "与本心沾不上半点边", "priority": 90, "category": "经文整句"},
    {"from": "感受到了亲近了", "to": "感受到了清净", "priority": 85, "category": "心性见知"},
    {"from": "他就以为见到了本性了", "to": "他就以为见到了本心了", "priority": 70, "category": "心性见知", "warning": "仅在“以为见到了本心”语境"},
    {"from": "那都是战士的一种感受", "to": "那都是暂时的一种感受", "priority": 85, "category": "心性见知"},
    {"from": "是光阴蒙头是驴前马后的事", "to": "是光影门头、驴前马后的事", "priority": 90, "category": "禅宗术语"},
    {"from": "这些净身净灭他不是常驻的真心", "to": "这些境生境灭，都不是常住的真心", "priority": 90, "category": "经文整句"},
    {"from": "因为这个征信它只是默契而得", "to": "因为这个真心，只是默契而得", "priority": 85, "category": "心性见知"},
    {"from": "困惑当中不见其形", "to": "空谷中不见其形", "priority": 85, "category": "禅宗术语"},
    {"from": "却能够深深相印", "to": "却能够声声相应", "priority": 85, "category": "禅宗术语"},
    {"from": "所以不用一时想", "to": "所以不用意识想", "priority": 85, "category": "心性见知"},
    {"from": "自信与本性混为一体", "to": "自性与本心浑然一体", "priority": 90, "category": "心性见知"},
    {"from": "也不见近景当下便是", "to": "也不见境界，当下便是", "priority": 85, "category": "禅宗术语"},
    {"from": "这样子才是怯弱", "to": "这样子才是契入", "priority": 85, "category": "禅宗术语"},
    {"from": "因为他这是自新印证自身的境界", "to": "因为只是自心印证，圣智自证的境界", "priority": 90, "category": "禅宗术语"},
    {"from": "但知无心霍梧接得", "to": "但知无心，忽悟即得", "priority": 90, "category": "经文整句"},
    {"from": "起心去悟他要去会他要去正他", "to": "起心去悟它、要去会它、要去证它", "priority": 90, "category": "经文整句"},
    {"from": "就如在头上按头", "to": "就如在头上安头", "priority": 85, "category": "禅宗术语"},
    {"from": "这样子有救月球粤原料所以就是说想要误入诀窍",
     "to": "越求越远了。所以祖师说，想要悟入，诀窍", "priority": 95, "category": "禅宗术语"},
    {"from": "他不是变成了莫氏没有知觉了", "to": "不是变成了木石、没有知觉了", "priority": 90, "category": "经文整句"},
    {"from": "他不是草木瓦斯", "to": "不是草木瓦石", "priority": 85, "category": "经文整句"},
    {"from": "他只是不曾肢解不利的知见", "to": "只是不存知解、不立知见", "priority": 90, "category": "经文整句"},
    {"from": "想要悟道的这么个概念", "to": "想要悟道的妄念", "priority": 85, "category": "心性见知"},
    {"from": "只要当下能够写下追逐的心周某的心求道的心", "to": "只要当下能够息下追逐的心、琢磨的心、求道的心", "priority": 90, "category": "经文整句"},
    {"from": "能够在一年写出来忽然就能够等我本心", "to": "能够在一念息处豁然就顿悟，本心", "priority": 95, "category": "经文整句"},
    {"from": "当下就能够现钱", "to": "当下就能够现前", "priority": 85, "category": "心性见知"},
    {"from": "因为本来就在他不用后天去修车", "to": "因为本来就在，不用后天去修成", "priority": 85, "category": "心性见知"},
    {"from": "就不是一个我在吃饭", "to": "不思一个“我在吃饭”", "priority": 85, "category": "经文整句"},
    {"from": "一念不生前后间断", "to": "一念不生，前后际断", "priority": 85, "category": "经文整句"},
    {"from": "凡事从心里头起了一个念头", "to": "凡是从心里头起了一个念头", "priority": 85, "category": "其他"},
    {"from": "我要学才", "to": "“我要学禅”", "priority": 70, "category": "其他", "warning": "仅在“我要学禅”语境"},
    {"from": "都是用心的你去如果越是去刻意去追求", "to": "都是用心在拟取。如果越是刻意去追求", "priority": 90, "category": "心性见知"},
    {"from": "越是用妄心去攀援本性那就理智信就越遥远了", "to": "越是用妄心去攀缘，离自性就越来越远了", "priority": 90, "category": "心性见知"},
    {"from": "是有学道分", "to": "始有学道分", "priority": 85, "category": "经文整句"},
    {"from": "齐鲁心就是东想西想", "to": "歧路心，就是东想西想", "priority": 85, "category": "经文整句"},
    {"from": "我是反腐我要修成佛", "to": "“我是凡夫，我要修成佛”", "priority": 85, "category": "心性见知"},
    {"from": "要求真西方", "to": "要求生西方", "priority": 85, "category": "经文整句"},
    {"from": "其实这些都是齐鲁", "to": "其实这些都是歧路", "priority": 85, "category": "经文整句"},
    {"from": "凡是有我要如何的那都是属于记录", "to": "凡是有“我要如何如何”的，那都是属于歧路", "priority": 90, "category": "经文整句"},
    {"from": "取一个涅盘是一个生死", "to": "取涅槃、舍生死", "priority": 85, "category": "经文整句"},
    {"from": "去取一个雾舍一个迷", "to": "取悟、舍迷", "priority": 85, "category": "经文整句"},
    {"from": "总是检查取舍", "to": "总是拣择取舍", "priority": 85, "category": "经文整句"},
    {"from": "今夜不再去4处流浪追逐", "to": "心也不再去四处流浪追逐", "priority": 90, "category": "经文整句"},
    {"from": "就如同墨石一般", "to": "就如同木石一般", "priority": 85, "category": "经文整句"},
    {"from": "没有造者分别", "to": "没有造作分别", "priority": 85, "category": "经文整句"},
    {"from": "就如末时之无心", "to": "就如木石之无心", "priority": 90, "category": "经文整句"},
    {"from": "但是末时它遇到冲它会则为生", "to": "但是木石遇到春则会生", "priority": 90, "category": "经文整句"},
    {"from": "遇到秋它则会弱", "to": "遇到秋则会落", "priority": 85, "category": "经文整句"},
    {"from": "它不成前一年我要生长", "to": "它不曾起一念“我要生长”", "priority": 90, "category": "经文整句"},
    {"from": "不成前一年我要凋零", "to": "也不曾起一念“我要凋零”", "priority": 90, "category": "经文整句"},
    {"from": "这个末世他如找回两他会他会被烧为炭", "to": "这个木石，被凿为梁，被烧为炭", "priority": 95, "category": "经文整句"},
    {"from": "他也不曾企业你我是栋梁", "to": "它也不曾起一念“我是栋梁”", "priority": 90, "category": "经文整句"},
    {"from": "也不会企业你我是灰烬", "to": "也不会起一念“我是灰烬”", "priority": 90, "category": "经文整句"},
    {"from": "节食能于挥龙得舍苦乐生死自己心不动摇", "to": "就是能于毁誉、得失、苦乐、生死之际，心不动摇", "priority": 95, "category": "经文整句"},
    {"from": "它不是在指麻木时节", "to": "不是指麻木死寂", "priority": 85, "category": "经文整句"},
    {"from": "不被妄念武侠也心不会随着境界转", "to": "不被妄念能够裹挟。心不会随着境界转", "priority": 90, "category": "经文整句"},
    {"from": "死有学到凤这样才能够落此中文", "to": "始有学道分，这样才能够入此宗门", "priority": 90, "category": "经文整句"},
    {"from": "这便是活得莫死", "to": "这便是活的木石", "priority": 85, "category": "禅宗术语"},
    {"from": "如果用心你学取舍", "to": "若用心拟学取", "priority": 85, "category": "经文整句"},
    {"from": "去米求得找到", "to": "去求得、去找到", "priority": 85, "category": "其他"},
    {"from": "这要是在你心动念", "to": "只要是拟心动念", "priority": 85, "category": "心性见知"},
    {"from": "那就是钻圆钻圆而去", "to": "那就是转远而去", "priority": 90, "category": "禅宗术语"},
    {"from": "当我们不弃这个心思", "to": "当我们不起这个心时", "priority": 85, "category": "心性见知"},
    {"from": "那么殉剑就变成了二法", "to": "那么瞬间就变成了二法", "priority": 85, "category": "心性见知"},
]

# 去重 / 去 no-op
_seen = set(); _uniq = []
for r in NEW_RULES:
    if r['from'] == r['to']:
        continue
    if r['from'] in _seen:
        continue
    _seen.add(r['from']); _uniq.append(r)
NEW_RULES = _uniq


def main():
    # 预检：from 必须出现在 L8 原始 ASR，确保规则能命中真实文本
    asr = L8_ASR.read_text(encoding='utf-8')
    matched = [r for r in NEW_RULES if r['from'] in asr]
    rejected = [r for r in NEW_RULES if r['from'] not in asr]

    print(f"候选规则：{len(NEW_RULES)} 条")
    print(f"  预检命中 L8 原文：{len(matched)} 条")
    print(f"  预检未命中（不收录）：{len(rejected)} 条")
    if rejected:
        print("  —— 未命中清单（from 在 L8 原始 ASR 中找不到，请核对标点/用字）——")
        for r in rejected:
            print(f"     ✗ {r['from']}  →  {r['to']}")

    dict_data = json.loads(DICT_PATH.read_text(encoding='utf-8'))

    # 删除误伤规则
    deleted = 0
    if RULES_TO_DELETE:
        before = len(dict_data['rules'])
        del_set = set(RULES_TO_DELETE)
        dict_data['rules'] = [r for r in dict_data['rules'] if r['from'] not in del_set]
        deleted = before - len(dict_data['rules'])

    existing = {r['from'] for r in dict_data['rules']}
    added = 0; skipped = 0
    for r in matched:
        if r['from'] in existing:
            skipped += 1
            continue
        dict_data['rules'].append(r)
        existing.add(r['from'])
        added += 1

    dict_data['meta']['version'] = '6.3'
    dict_data['meta']['date'] = '2026-05-31'
    dict_data['meta']['total_entries'] = len(dict_data['rules'])
    dict_data['meta']['changelog'].append({
        "version": "6.3",
        "date": "2026-05-31",
        "note": (
            f"L8《宛陵录》全量回流（强化学习）— 删除 {deleted} 条，新增 {added} 条。"
            "覆盖底本【问 8 本来无一物】【问 9 即心是佛】【问 9-续 祖师西来唯传心佛】"
            "【问 9-续 2 十方诸佛/拈花迦叶/无为法门/心如木石】。"
            "公案专名：六祖大师/灵山会/摩诃迦叶/大迦叶破颜微笑/舂米踏碓；"
            "经文整句：菩提无是处亦无无知解/即心是佛/心心不异故名为祖/顿超三乘一切诸位/"
            "心如木石始有学道分/付嘱于摩诃迦叶/尽虚空遍法界；"
            "音变：留住→六祖/联赛→灵山/魔佛家世→摩诃迦叶/末时→木石/齐鲁→歧路/殉剑→瞬间。"
            "全部经预检确认命中 L8 原始 ASR。"
        )
    })

    DICT_PATH.write_text(json.dumps(dict_data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n✓ 词典已升级到 v{dict_data['meta']['version']}")
    print(f"  删除：{deleted} 条；新增：{added} 条（跳过已存在 {skipped} 条）")
    print(f"  总规则数：{dict_data['meta']['total_entries']}")


if __name__ == '__main__':
    main()

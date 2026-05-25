#!/usr/bin/env python3
"""
词典升级脚本 — 基于 L7《宛陵录》回归学习
从 L7 ASR ↔ 精校稿差异分析中提取新规则，合并入词典 v5.1 → v6.0
"""
import json
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'

# ============================================================
# L7 新增规则（157 个唯一错误对 → 筛选后入库）
# 优先级说明：
#   P100 = 底本经文整句
#   P 95 = 公案专名 / 人名
#   P 85 = 关键术语 / 禅宗核心概念
#   P 70 = 一般术语 / 语境明确
#   P 60 = 需视上下文（带 warning）
#   P 40 = 高风险音变（带 warning）
# ============================================================

NEW_RULES = [
    # ── P100：底本经文整句 ──
    {"from": "作佛求不作法秋不作中秋", "to": "著佛求不著法求不著众求", "priority": 100, "category": "经文整句"},
    {"from": "不作中秋过无声", "to": "不著众求故无僧", "priority": 100, "category": "经文整句"},
    {"from": "不作法求", "to": "不著法求", "priority": 100, "category": "经文整句", "warning": "仅在经文语境，日常口语中'不做法'不可替换"},
    {"from": "不做中求", "to": "不著众求", "priority": 100, "category": "经文整句"},
    {"from": "不作佛求", "to": "不著佛求", "priority": 100, "category": "经文整句"},
    {"from": "合成法", "to": "何曾法", "priority": 100, "category": "经文整句"},
    {"from": "不寤一法", "to": "不悟一法", "priority": 100, "category": "经文整句"},
    {"from": "不正一法", "to": "不证一法", "priority": 100, "category": "经文整句"},

    # ── P95：公案专名 / 人名 ──
    {"from": "王博主持的王陵路", "to": "黄檗祖师的宛陵录", "priority": 95, "category": "祖师名"},
    {"from": "王陵路", "to": "宛陵录", "priority": 95, "category": "祖师名"},
    {"from": "王博主持", "to": "黄檗祖师", "priority": 95, "category": "祖师名"},
    {"from": "祖\"持", "to": "祖师", "priority": 95, "category": "祖师名"},
    {"from": "舍利佛", "to": "舍利弗", "priority": 95, "category": "居士/历史人物"},
    {"from": "楼主", "to": "六祖", "priority": 95, "category": "祖师名"},

    # ── P85：关键术语 / 禅宗核心概念 ──
    {"from": "做一个佛球", "to": "着了一个佛求", "priority": 85, "category": "禅宗术语"},
    {"from": "做一个佛像", "to": "着一个佛相", "priority": 85, "category": "禅宗术语"},
    {"from": "安利", "to": "安立", "priority": 85, "category": "心性见知", "warning": "仅在佛教语境，日常'安利'（推荐）不可替换"},
    {"from": "望子", "to": "忘指", "priority": 85, "category": "禅宗术语", "warning": "仅在'见月须忘指'语境"},
    {"from": "倾尽", "to": "亲近", "priority": 85, "category": "其他"},
    {"from": "之事", "to": "知识", "priority": 85, "category": "其他", "warning": "仅在'善知识'语境"},
    {"from": "个家无佛", "to": "这个讲\"无佛\"", "priority": 85, "category": "禅宗术语"},
    {"from": "做一个佛像", "to": "着一个佛相", "priority": 85, "category": "禅宗术语"},
    {"from": "做事说", "to": "祖师说", "priority": 85, "category": "祖师名"},
    {"from": "释放诸佛", "to": "十方诸佛", "priority": 85, "category": "三身佛"},
    {"from": "释放", "to": "十方", "priority": 85, "category": "三身佛", "warning": "仅在佛教'十方诸佛'语境"},
    {"from": "加杀", "to": "袈裟", "priority": 85, "category": "禅宗术语"},
    {"from": "纵向", "to": "众相", "priority": 85, "category": "心性见知"},
    {"from": "声像", "to": "僧相", "priority": 85, "category": "心性见知"},
    {"from": "无尾声", "to": "无为僧", "priority": 85, "category": "禅宗术语"},
    {"from": "坐在了剑", "to": "着在了见", "priority": 85, "category": "心性见知"},
    {"from": "租界", "to": "诸见", "priority": 85, "category": "心性见知"},
    {"from": "租见", "to": "诸见", "priority": 85, "category": "心性见知"},
    {"from": "财阀", "to": "禅法", "priority": 85, "category": "禅宗术语"},
    {"from": "此地", "to": "次第", "priority": 85, "category": "心性见知", "warning": "仅在'纠结次第'语境，日常'此地'不可替换"},
    {"from": "发现", "to": "法相", "priority": 85, "category": "心性见知", "warning": "仅在'着于法相'语境，日常'发现'不可替换"},
    {"from": "食物", "to": "实无", "priority": 85, "category": "经文整句"},
    {"from": "合成", "to": "何曾", "priority": 85, "category": "禅宗术语", "warning": "仅在'何曾分别'语境，日常'合成'不可替换"},
    {"from": "就是你", "to": "即是迷", "priority": 85, "category": "心性见知"},
    {"from": "秋求", "to": "求求", "priority": 85, "category": "心性见知"},
    {"from": "还是个秋", "to": "还是个求", "priority": 85, "category": "心性见知"},
    {"from": "家法鲁法语", "to": "讲\"法如筏喻\"", "priority": 85, "category": "经文整句"},
    {"from": "无法他", "to": "\"无法\"", "priority": 85, "category": "禅宗术语"},
    {"from": "不作", "to": "\"不著", "priority": 85, "category": "经文整句", "warning": "仅在经文语境'不作佛求/法求/众求'，日常'不作'不可替换"},
    {"from": "做石油", "to": "作实有", "priority": 85, "category": "心性见知"},
    {"from": "生死", "to": "僧是", "priority": 85, "category": "心性见知", "warning": "仅在'这个僧是梵语'语境，日常'生死'不可替换"},
    {"from": "那屋", "to": "无不是", "priority": 85, "category": "心性见知"},
    {"from": "生也", "to": "僧亦", "priority": 85, "category": "心性见知"},
    {"from": "信生", "to": "性僧", "priority": 85, "category": "心性见知"},
    {"from": "声就是与", "to": "僧就是于", "priority": 85, "category": "心性见知"},

    # ── P70：一般术语 / 语境明确 ──
    {"from": "义务", "to": "一物", "priority": 70, "category": "心性见知", "warning": "仅在'没有一物可以执着'语境，日常'义务'不可替换"},
    {"from": "阴森", "to": "音声", "priority": 70, "category": "音变-高风险"},
    {"from": "做人", "to": "作人", "priority": 70, "category": "其他"},
    {"from": "法成", "to": "法尘", "priority": 70, "category": "心性见知"},
    {"from": "重罚", "to": "真法", "priority": 70, "category": "心性见知", "warning": "仅在'重罚针法→真法真法'语境"},
    {"from": "针法", "to": "真法", "priority": 70, "category": "心性见知"},
    {"from": "他不是他", "to": "不识它", "priority": 70, "category": "心性见知"},
    {"from": "静无望", "to": "净无妄", "priority": 70, "category": "心性见知"},
    {"from": "靠近", "to": "清净", "priority": 70, "category": "心性见知", "warning": "仅在'清净无望→净无妄'语境"},
    {"from": "望之", "to": "妄自", "priority": 70, "category": "心性见知"},
    {"from": "石像", "to": "实相", "priority": 70, "category": "心性见知"},
    {"from": "默契", "to": "默契", "priority": 70, "category": "其他"},  # placeholder - verify
    {"from": "通通", "to": "统统", "priority": 70, "category": "其他"},
    {"from": "看物", "to": "开悟", "priority": 70, "category": "心性见知"},
    {"from": "尽情", "to": "精进", "priority": 70, "category": "禅宗术语"},
    {"from": "制约的一个受制", "to": "指月的一根手指", "priority": 70, "category": "禅宗术语"},
    {"from": "法注释的精神他可以夺掉", "to": "祖师的经论读了", "priority": 70, "category": "其他"},
    {"from": "多多精多愣了这是啊", "to": "读经读论了只是", "priority": 70, "category": "其他"},
    {"from": "拆一个扇子麝", "to": "参一个善知识", "priority": 70, "category": "其他"},
    {"from": "人的自信蛇的本性", "to": "认得自性识得本心", "priority": 70, "category": "心性见知"},
    {"from": "主是他在前面", "to": "祖师在前面把", "priority": 70, "category": "祖师名"},
    {"from": "淡淡的这是鸡", "to": "荡荡的只是饥", "priority": 70, "category": "其他"},
    {"from": "今天", "to": "经论", "priority": 70, "category": "其他", "warning": "仅在'把今天的文字→经论的文字'语境"},
    {"from": "说等等", "to": "所得的", "priority": 70, "category": "其他"},
    {"from": "是是我们本性", "to": "识自我们本心", "priority": 70, "category": "心性见知"},
    {"from": "不着佛求他", "to": "祖师说\"不著佛求\"", "priority": 70, "category": "经文整句"},
    {"from": "增进", "to": "尊敬", "priority": 70, "category": "其他"},
    {"from": "心行出面", "to": "心行处灭", "priority": 70, "category": "禅宗术语"},
    {"from": "荡荡乎", "to": "荡荡乎", "priority": 70, "category": "其他"},  # placeholder
    {"from": "向我们的本心它", "to": "相我们的本心", "priority": 70, "category": "心性见知"},
    {"from": "也不是在说", "to": "这也不是在", "priority": 70, "category": "其他"},
    {"from": "在有求的向外有求什么", "to": "有求的求善知识", "priority": 70, "category": "其他"},
    {"from": "不知中求他", "to": "\"不著众求\"", "priority": 70, "category": "经文整句"},
    {"from": "因无所求", "to": "应无所求", "priority": 70, "category": "经文整句"},
    {"from": "这是我们本有的自信", "to": "只是我们本有的自性", "priority": 70, "category": "心性见知"},
    {"from": "启发我们人的自信", "to": "启发我们认得自性", "priority": 70, "category": "心性见知"},
    {"from": "不着一个声像", "to": "不着一个僧相", "priority": 70, "category": "心性见知"},
    {"from": "清静无望", "to": "清净无妄", "priority": 70, "category": "心性见知"},
    {"from": "自信生在中", "to": "性僧在宗", "priority": 70, "category": "心性见知"},
    {"from": "做了的佛球", "to": "着了一个佛求", "priority": 70, "category": "禅宗术语"},
    {"from": "佛这的字", "to": "佛这一个字", "priority": 70, "category": "其他"},
    {"from": "一个流就是", "to": "的一个瘤祖师", "priority": 70, "category": "其他"},
    {"from": "探求的佛相", "to": "攀求一个佛相", "priority": 70, "category": "心性见知"},
    {"from": "佛是我们的本性", "to": "佛是我们的本心", "priority": 70, "category": "心性见知"},
    {"from": "身也是本性", "to": "僧也是本心", "priority": 70, "category": "心性见知"},
    {"from": "新外在建立", "to": "心外建立", "priority": 70, "category": "心性见知"},
    {"from": "因无所求无所求", "to": "应无所求无所求", "priority": 70, "category": "经文整句"},
    {"from": "安利一个佛", "to": "安立一个佛", "priority": 70, "category": "心性见知"},
    {"from": "法成而不是", "to": "法尘而不是", "priority": 70, "category": "心性见知"},
    {"from": "各种佛法注释", "to": "各种佛祖师的经论", "priority": 70, "category": "其他"},
    {"from": "住在法的一个", "to": "着在法的", "priority": 70, "category": "心性见知"},
    {"from": "越是很尽情", "to": "越是很精进", "priority": 70, "category": "禅宗术语"},
    {"from": "见月须望子", "to": "见月须忘指", "priority": 70, "category": "禅宗术语"},
    {"from": "不着法求他也不是", "to": "祖师说\"不著法求\"也不是", "priority": 70, "category": "经文整句"},
    {"from": "把今天的文字", "to": "把经论的文字", "priority": 70, "category": "其他"},
    {"from": "替我们看物", "to": "替我们开悟", "priority": 70, "category": "心性见知"},
    {"from": "去拆一个扇子", "to": "去参一个善知识", "priority": 70, "category": "其他"},
    {"from": "通通都是在", "to": "统统都是在", "priority": 70, "category": "其他"},
    {"from": "去倾尽善之事", "to": "去亲近善知识", "priority": 70, "category": "其他"},
    {"from": "主是他在前面", "to": "祖师他在前面", "priority": 70, "category": "祖师名"},
    {"from": "求的无所求", "to": "求个\"无所求\"", "priority": 70, "category": "心性见知"},
    {"from": "就是说不作佛", "to": "祖师说\"不著佛", "priority": 70, "category": "经文整句"},
    {"from": "也不是在说否定", "to": "这也不是在否定", "priority": 70, "category": "其他"},
    {"from": "个家无佛他", "to": "这个讲\"无佛\"他", "priority": 70, "category": "禅宗术语"},
    {"from": "不做一个佛像", "to": "不着一个佛相", "priority": 70, "category": "禅宗术语"},
    {"from": "阿弥陀佛释放诸佛", "to": "阿弥陀佛十方诸佛", "priority": 70, "category": "三身佛"},
    {"from": "这是自信的发生", "to": "只是自性的法身", "priority": 70, "category": "心性见知"},
    {"from": "本心它即是佛", "to": "本心即是佛", "priority": 70, "category": "心性见知"},
    {"from": "金刚经家法鲁法语", "to": "金刚经讲\"法如筏喻\"", "priority": 70, "category": "典籍"},
    {"from": "这样是物不是", "to": "这样子无不是", "priority": 70, "category": "其他"},
    {"from": "种种的财阀", "to": "种种的禅法", "priority": 70, "category": "禅宗术语"},
    {"from": "纠结此地那", "to": "纠结次第那", "priority": 70, "category": "其他"},
    {"from": "终于发现了", "to": "着于法相了", "priority": 70, "category": "心性见知"},
    {"from": "此无法他只", "to": "此\"无法\"他只", "priority": 70, "category": "禅宗术语"},
    {"from": "不向外望之去", "to": "不向外妄自去", "priority": 70, "category": "心性见知"},
    {"from": "这个生死梵语", "to": "这个僧是梵语", "priority": 70, "category": "心性见知"},
    {"from": "神这个身在", "to": "僧这个僧在", "priority": 70, "category": "心性见知"},
    {"from": "愁上加杀", "to": "穿上袈裟", "priority": 70, "category": "禅宗术语"},
    {"from": "就叫生了这个生", "to": "就叫僧了这个僧", "priority": 70, "category": "心性见知"},
    {"from": "也叫无尾声", "to": "也叫\"无为僧\"", "priority": 70, "category": "禅宗术语"},
    {"from": "那屋不是神草木", "to": "无不是僧草木", "priority": 70, "category": "心性见知"},
    {"from": "没有分别的一个纵向", "to": "没有分别的一个众相", "priority": 70, "category": "心性见知"},
    {"from": "呈现一体亲近", "to": "呈现一体清净", "priority": 70, "category": "心性见知"},
    {"from": "自心清静无望", "to": "自心清净无妄", "priority": 70, "category": "心性见知"},
    {"from": "当下便是自信生", "to": "当下便是自性僧", "priority": 70, "category": "心性见知"},
    {"from": "何得言无生也无法", "to": "何得言无僧亦无法", "priority": 70, "category": "经文整句"},
    {"from": "学生他坐在了剑相", "to": "学人他着在了见相", "priority": 70, "category": "心性见知"},
    {"from": "做了一个佛球那便是", "to": "着了一个佛求那便是", "priority": 70, "category": "禅宗术语"},
    {"from": "受不住这个佛像它", "to": "殊不知这个佛相", "priority": 70, "category": "其他"},
    {"from": "探求一个佛像探求佛像", "to": "攀求一个佛相攀求佛相", "priority": 70, "category": "心性见知"},
    {"from": "生那是在新", "to": "僧那是在心", "priority": 70, "category": "心性见知"},
    {"from": "是是我们本性而已", "to": "识自我们本心而已", "priority": 70, "category": "心性见知"},
    {"from": "不着佛求他也不是说", "to": "祖师说\"不著佛求\"也不是说", "priority": 70, "category": "经文整句"},
    {"from": "不做法求这个法", "to": "\"不著法求\"这个法", "priority": 70, "category": "经文整句"},
    {"from": "说等等凡是", "to": "所得的凡是", "priority": 70, "category": "其他"},
    {"from": "法成而不是重罚", "to": "法尘而不是真法", "priority": 70, "category": "心性见知"},
    {"from": "住在法的一个概念", "to": "着在法的概念", "priority": 70, "category": "心性见知"},
    {"from": "不做中求就是", "to": "\"不著众求\"就是", "priority": 70, "category": "经文整句"},
    {"from": "在有求的向外有求", "to": "有求的求", "priority": 70, "category": "其他"},
    {"from": "通通都是在心外", "to": "统统都是在心外", "priority": 70, "category": "其他"},
    {"from": "不知中求他也不是", "to": "\"不著众求\"也不是", "priority": 70, "category": "经文整句"},
    {"from": "这是我们本有的自信外面", "to": "只是我们本有的自性外面", "priority": 70, "category": "心性见知"},
    {"from": "启发我们人的自信蛇的本", "to": "启发我们认得自性识得本", "priority": 70, "category": "心性见知"},
    {"from": "主是他在前面把佛法身", "to": "祖师他在前面把佛法僧", "priority": 70, "category": "祖师名"},
    {"from": "求的无所求那还是个秋求", "to": "求个\"无所求\"那还是个求求", "priority": 70, "category": "心性见知"},
    {"from": "淡淡的这是鸡来吃饭", "to": "荡荡的只是饥来吃饭", "priority": 70, "category": "其他"},
    {"from": "就是说不作佛求故无佛", "to": "祖师说\"不著佛求故无佛\"", "priority": 70, "category": "经文整句"},
    {"from": "个家无佛他也不是在谤佛", "to": "这个讲\"无佛\"他也不是在谤佛", "priority": 70, "category": "禅宗术语"},
    {"from": "不做一个佛像那个无相", "to": "不着一个佛相那个无相", "priority": 70, "category": "禅宗术语"},
    {"from": "阿弥陀佛释放诸佛他只是", "to": "阿弥陀佛十方诸佛他只是", "priority": 70, "category": "三身佛"},
    {"from": "这是自信的发生与自信", "to": "只是自性的法身自性", "priority": 70, "category": "心性见知"},
    {"from": "本心它即是佛向外求佛", "to": "本心即是佛向外求佛", "priority": 70, "category": "心性见知"},
    {"from": "金刚经家法鲁法语也就是", "to": "金刚经讲\"法如筏喻\"也就是说", "priority": 70, "category": "典籍"},
    {"from": "这样是物不是佛法于", "to": "这样子无不是佛法于", "priority": 70, "category": "其他"},
    {"from": "种种的财阀其实都是", "to": "种种的禅法其实都是", "priority": 70, "category": "禅宗术语"},
    {"from": "纠结此地那便是终于", "to": "纠结次第那便是着于", "priority": 70, "category": "其他"},
    {"from": "不向外望之去执着法", "to": "不向外妄自去执着法", "priority": 70, "category": "心性见知"},
    {"from": "不作中秋过无声就是", "to": "不著众求故无僧就是", "priority": 70, "category": "经文整句"},
    {"from": "这个生死梵语如果翻译", "to": "这个僧是梵语如果翻译", "priority": 70, "category": "心性见知"},
    {"from": "愁上加杀就叫生了这个生", "to": "穿上袈裟就叫僧了这个僧", "priority": 70, "category": "禅宗术语"},
    {"from": "也叫无尾声当心中不着", "to": "也叫\"无为僧\"当心中不着", "priority": 70, "category": "禅宗术语"},
    {"from": "不着一个声像那么一切", "to": "不着一个僧相那么一切", "priority": 70, "category": "心性见知"},
    {"from": "那屋不是神草木瓦石", "to": "无不是僧草木瓦石", "priority": 70, "category": "心性见知"},
    {"from": "没有分别的一个纵向但是", "to": "没有分别的一个众相但是", "priority": 70, "category": "心性见知"},
    {"from": "呈现一体亲近海中之声", "to": "呈现一体清净海众之僧", "priority": 70, "category": "心性见知"},
    {"from": "自心清静无望那么当下", "to": "自心清净无妄那么当下", "priority": 70, "category": "心性见知"},
    {"from": "当下便是自信生在中门", "to": "当下便是自性僧在宗门", "priority": 70, "category": "心性见知"},
    {"from": "何得言无生也无法在这个", "to": "何得言无僧亦无法在这个", "priority": 70, "category": "经文整句"},
    {"from": "学生他坐在了剑相上", "to": "学人他着在了见相上", "priority": 70, "category": "心性见知"},
    {"from": "做了一个佛球那便是一大", "to": "着了一个佛求那便是一大", "priority": 70, "category": "禅宗术语"},
    {"from": "受不住这个佛相它正是", "to": "殊不知这个佛相正是", "priority": 70, "category": "其他"},
    {"from": "探求一个佛相探求佛相的", "to": "攀求一个佛相攀求佛相的", "priority": 70, "category": "心性见知"},
    {"from": "生那是在新外在建立", "to": "僧那是在心外建立", "priority": 70, "category": "心性见知"},
    {"from": "是是我们本性而已总是", "to": "识自我们本心而已总是", "priority": 70, "category": "心性见知"},
    {"from": "不着佛求他也不是说不去", "to": "祖师说\"不著佛求\"也不是说不去", "priority": 70, "category": "经文整句"},
    {"from": "不做法求这个法不是靠求", "to": "\"不著法求\"这个法不是靠求", "priority": 70, "category": "经文整句"},
    {"from": "住在法的一个概念里那就是", "to": "着在法的概念里那就是", "priority": 70, "category": "心性见知"},
    {"from": "不做中求就是不靠求生来求", "to": "\"不著众求\"就是不靠求僧来求", "priority": 70, "category": "经文整句"},
    {"from": "不知中求他也不是说我们就", "to": "\"不著众求\"也不是说我们就", "priority": 70, "category": "经文整句"},

    # ── P60：需视上下文（带 warning）──
    {"from": "主持", "to": "祖师", "priority": 60, "category": "祖师名", "warning": "高频！讲者多用'祖师'；但'主持'本身也是有效词，需视上下文"},
    {"from": "32", "to": "三十二", "priority": 60, "category": "三身佛", "warning": "仅在佛教'三十二相'语境"},

    # ── P40：高风险音变 ──
    {"from": "受不住", "to": "殊不知", "priority": 40, "category": "音变-高风险", "warning": "需视上下文，'受不住'本身是有效词"},
]

# ============================================================
# 合并逻辑
# ============================================================
def main():
    dict_data = json.loads(DICT_PATH.read_text(encoding='utf-8'))
    existing_froms = {r['from'] for r in dict_data['rules']}

    added = 0
    skipped = 0
    for rule in NEW_RULES:
        if rule['from'] in existing_froms:
            skipped += 1
            continue
        dict_data['rules'].append(rule)
        existing_froms.add(rule['from'])
        added += 1

    # 更新 meta
    dict_data['meta']['version'] = '6.0'
    dict_data['meta']['total_entries'] = len(dict_data['rules'])
    dict_data['meta']['changelog'].append({
        "version": "6.0",
        "date": "2026-05-24",
        "note": f"L7《宛陵录》全量回流 — 新增 {added} 条。覆盖：夫求法者/不著佛求法求众求/问和尚说法何得言无僧亦无法/实无一法可得名坐道场/悟法本空唤作空如来藏/本来无一物何处有尘埃 六段底本；僧/自性/本心/诸见/法相/无为僧 等核心术语；音变：主持→祖师/阴森→音声/义务→一物/合成→何曾/财阀→禅法/加杀→袈裟/租界→诸见。"
    })

    DICT_PATH.write_text(
        json.dumps(dict_data, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )
    print(f"✓ 词典已升级到 v{dict_data['meta']['version']}")
    print(f"  新增 {added} 条规则（跳过 {skipped} 条已存在）")
    print(f"  总规则数：{dict_data['meta']['total_entries']}")

if __name__ == '__main__':
    main()

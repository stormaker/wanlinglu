#!/usr/bin/env python3
"""
词典升级 v6.1 → v6.2 — L7 二轮精修

v6.1 删除了"一个→的"误伤规则，恢复 ASR 真实输出后，发现 v6.1 中
有部分规则是基于"v6.0 误伤后"的输入写的（如"做了的佛球"），
对真实 ASR 文本无效。本补丁补齐这些规则，并新增 L7 残差中明确的核心条目。
"""
import json
from pathlib import Path

ROOT = Path('/Volumes/Docs/IO/黄檗祖师_宛陵录 AI校对')
DICT_PATH = ROOT / '处理脚本和语料' / '宁波口音佛教讲经_ASR词典.json'

NEW_RULES = [
    # ─── P95 — L7 核心：祖师/讲法 ───
    {"from": "所以主持他就给我们", "to": "所以祖师他就给我们", "priority": 95, "category": "祖师名"},
    {"from": "所在这个时候主持回答说", "to": "在这个时候，祖师回答说", "priority": 95, "category": "祖师名"},
    {"from": "时候主持回答说", "to": "时候，祖师回答说", "priority": 95, "category": "祖师名"},
    {"from": "时候主持回答", "to": "时候，祖师回答", "priority": 95, "category": "祖师名"},

    # ─── P95 — L7 经文段落 ───
    {"from": "不著法秋不著中秋", "to": "不著法求，不著众求", "priority": 95, "category": "经文整句"},
    {"from": "不著中秋应无所求", "to": "不著众求，应无所求", "priority": 95, "category": "经文整句"},
    {"from": "不着众求故无生这段话", "to": "不著众求故无僧。这段话", "priority": 95, "category": "经文整句"},
    {"from": "故无生这段话", "to": "故无僧。这段话", "priority": 95, "category": "经文整句"},

    # ─── P90 — 着了一个佛求 / 不在 一个 → 一个 ───
    {"from": "做了一个佛球", "to": "着了一个佛求", "priority": 90, "category": "禅宗术语"},
    {"from": "做了一个佛球那便是", "to": "着了一个佛求，那便是", "priority": 90, "category": "禅宗术语"},
    {"from": "心中又多长出来一个流", "to": "心中又多长出来的一个瘤", "priority": 90, "category": "禅宗术语"},
    {"from": "一个流就是说佛这一个字", "to": "一个瘤。祖师说，\"佛\"这一个字", "priority": 90, "category": "禅宗术语"},
    {"from": "出来一个流", "to": "出来的一个瘤", "priority": 90, "category": "禅宗术语"},

    # ─── P85 — 主持 → 祖师 (compound only, never short alone) ───
    {"from": "主持他就给我们", "to": "祖师他就给我们", "priority": 85, "category": "祖师名"},
    {"from": "主持他在前面", "to": "祖师他在前面", "priority": 85, "category": "祖师名"},
    {"from": "主持回答说如果", "to": "祖师回答说，如果", "priority": 85, "category": "祖师名"},
    {"from": "主持回答说", "to": "祖师回答说", "priority": 85, "category": "祖师名"},
    {"from": "所以主持", "to": "所以祖师", "priority": 85, "category": "祖师名", "warning": "高风险！'主持'是常用词，仅在'所以祖师'语境替换"},

    # ─── P85 — 这是啊 (高频，L7 多次) ───
    {"from": "这是啊叫我们", "to": "只是叫我们", "priority": 85, "category": "其他"},
    {"from": "这是啊在家里吃饭", "to": "只是饥来吃饭", "priority": 85, "category": "其他"},
    {"from": "这是啊在家里", "to": "只是饥来", "priority": 85, "category": "其他"},
    {"from": "这是啊", "to": "只是", "priority": 85, "category": "其他", "warning": "L7 ASR 高频，'这是啊'多为口语错位，需视上下文（'就是啊'语气词不动）"},

    # ─── P85 — 它名为 ___法 系列 ───
    {"from": "它名为叫物法", "to": "它名为悟法", "priority": 85, "category": "经文整句"},
    {"from": "它名为叫正法", "to": "它名为证法", "priority": 85, "category": "经文整句"},
    {"from": "叫物法", "to": "悟法", "priority": 85, "category": "经文整句", "warning": "仅在'名为悟法'语境"},
    {"from": "叫正法", "to": "证法", "priority": 85, "category": "经文整句", "warning": "仅在'名为证法'语境"},

    # ─── P85 — "就是你" → "即是迷" / "就是我" → "即是妄" ───
    {"from": "那就是你若无所求那全体皆是佛", "to": "那即是迷；若无所求，那全体皆是佛", "priority": 85, "category": "禅宗术语"},
    {"from": "若有所求那就是你", "to": "若有所求，那即是迷", "priority": 85, "category": "禅宗术语"},
    {"from": "有求之处那就是你", "to": "有求之处，那即是迷", "priority": 85, "category": "禅宗术语"},
    {"from": "有得之处那就是我", "to": "有得之处，那即是妄", "priority": 85, "category": "禅宗术语"},
    {"from": "那就是你有得之处那就是我", "to": "那即是迷；有得之处，那即是妄", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 一种主张 / 自在 ───
    {"from": "法无拘束的一种主张", "to": "法无拘束的一种自在", "priority": 85, "category": "禅宗术语"},
    {"from": "无拘束的一种主张", "to": "无拘束的一种自在", "priority": 85, "category": "禅宗术语"},
    {"from": "一种主张当不再去求佛", "to": "一种自在。当不再去求佛", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 他这是无外在 / 他这是我们自性 ───
    {"from": "所以说无佛他这是无外在妄想", "to": "所以说无佛，只是无外在妄想", "priority": 85, "category": "心性见知"},
    {"from": "他这是无外在妄想", "to": "只是无外在妄想", "priority": 85, "category": "心性见知"},
    {"from": "他这是我们自性", "to": "只是我们自性", "priority": 85, "category": "心性见知"},
    {"from": "他这是我们", "to": "只是我们", "priority": 85, "category": "心性见知", "warning": "仅在'他这是我们自性/本心'语境"},
    {"from": "它这是我们", "to": "只是我们", "priority": 85, "category": "心性见知", "warning": "仅在'它这是我们心上的影像'语境"},
    {"from": "它这是我们心上", "to": "只是我们心上", "priority": 85, "category": "心性见知"},

    # ─── P85 — 它不是在指 / 不是指 ───
    {"from": "它不是在指剃了头", "to": "不是指剃了头", "priority": 85, "category": "心性见知"},
    {"from": "它不是在指", "to": "不是指", "priority": 85, "category": "心性见知", "warning": "仅在'这个僧不是指剃了头'语境"},

    # ─── P85 — 神/僧 在 L7 残留语境 ───
    {"from": "真正的一个神这个身", "to": "真正的一个僧。这个\"僧\"", "priority": 85, "category": "心性见知"},
    {"from": "一个神这个身在这个地方", "to": "一个僧。这个\"僧\"在这个地方", "priority": 85, "category": "心性见知"},
    {"from": "就叫生了这个生它", "to": "就叫僧了，这个\"僧\"", "priority": 85, "category": "心性见知"},
    {"from": "生了这个生它", "to": "僧了这个\"僧\"", "priority": 85, "category": "心性见知"},
    {"from": "一切山河大地那屋不是神", "to": "一切山河大地无不是僧", "priority": 85, "category": "心性见知"},
    {"from": "山河大地那屋不是神", "to": "山河大地无不是僧", "priority": 85, "category": "心性见知"},
    {"from": "草木瓦石也是神", "to": "草木瓦石也是僧", "priority": 85, "category": "心性见知"},
    {"from": "也是神所以说无声", "to": "也是僧。所以说，无僧", "priority": 85, "category": "心性见知"},
    {"from": "所以说无声这是没有", "to": "所以说，无僧，只是没有", "priority": 85, "category": "心性见知"},
    {"from": "无声这是没有分别", "to": "无僧，只是没有分别", "priority": 85, "category": "心性见知"},
    {"from": "海中之声就是与自心", "to": "海众之僧，就是于自心", "priority": 85, "category": "心性见知"},
    {"from": "海中之声", "to": "海众之僧", "priority": 85, "category": "心性见知"},

    # ─── P85 — 蛇的本心 ───
    {"from": "认得自性蛇的本心", "to": "认得自性、识得本心", "priority": 85, "category": "心性见知"},
    {"from": "自性蛇的本心", "to": "自性、识得本心", "priority": 85, "category": "心性见知"},
    {"from": "蛇的本心", "to": "识得本心", "priority": 85, "category": "心性见知", "warning": "仅在'认得自性识得本心'语境"},

    # ─── P85 — 中文/宗门 (v6.0 反向规则已删除) ───
    {"from": "翻译成宗门的话", "to": "翻译成中文的话", "priority": 85, "category": "其他"},
    {"from": "翻译成宗门", "to": "翻译成中文", "priority": 85, "category": "其他", "warning": "L7 ASR'中文'被误识为'宗门'"},

    # ─── P85 — 真正/尊重 ───
    {"from": "所以祖师说尊重求法的人", "to": "所以祖师说，真正求法的人", "priority": 85, "category": "禅宗术语"},
    {"from": "祖师说尊重求法", "to": "祖师说，真正求法", "priority": 85, "category": "禅宗术语"},
    {"from": "尊重求法的人", "to": "真正求法的人", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 总是说 不着佛求 → 祖师说"不著佛求" ───
    {"from": "本心而已总是说不着佛求他也不是说", "to": "本心而已。祖师说\"不著佛求\"，也不是说", "priority": 85, "category": "经文整句"},
    {"from": "总是说不着佛求他", "to": "祖师说\"不著佛求\"", "priority": 85, "category": "经文整句"},
    {"from": "总是说不着佛求", "to": "祖师说\"不著佛求\"", "priority": 85, "category": "经文整句"},

    # ─── P85 — 如是他说不着法求他也不是事 ───
    {"from": "如是他说不着法求他也不是事就叫我们", "to": "祖师说\"不著法求\"，也不是叫我们", "priority": 85, "category": "经文整句"},
    {"from": "如是他说不着法求他也不是事", "to": "祖师说\"不著法求\"，也不是", "priority": 85, "category": "经文整句"},
    {"from": "如是他说不着法求", "to": "祖师说\"不著法求\"", "priority": 85, "category": "经文整句"},

    # ─── P85 — 不知中求他也不是 ───
    {"from": "不知中求他也不是说我们就", "to": "\"不著众求\"，也不是说我们就", "priority": 85, "category": "经文整句"},
    {"from": "不知中求他也不是说", "to": "\"不著众求\"，也不是说", "priority": 85, "category": "经文整句"},
    {"from": "不知中求他", "to": "\"不著众求\"", "priority": 85, "category": "经文整句"},

    # ─── P85 — 这个讲无佛他 / 这个无法他 ───
    {"from": "这个讲无佛他也不是在谤佛", "to": "这个讲\"无佛\"，也不是在谤佛", "priority": 85, "category": "经文整句"},
    {"from": "讲无佛他也不是", "to": "讲\"无佛\"，也不是", "priority": 85, "category": "经文整句"},
    {"from": "此无法他只是", "to": "此\"无法\"，只是", "priority": 85, "category": "经文整句"},

    # ─── P85 — 因信故有法 ───
    {"from": "所以说法他不知法因心故有法", "to": "所以说，法不自法，因心故有法", "priority": 85, "category": "经文整句"},
    {"from": "他不知法因心故有法", "to": "法不自法，因心故有法", "priority": 85, "category": "经文整句"},
    {"from": "法他不知法", "to": "法不自法", "priority": 85, "category": "经文整句"},

    # ─── P85 — 法成何/从何 ───
    {"from": "心若不生这个法它成何", "to": "心若不生，这个法从何", "priority": 85, "category": "经文整句"},
    {"from": "这个法它成何", "to": "这个法从何", "priority": 85, "category": "经文整句"},

    # ─── P85 — 它就是心心就是法他不是 ───
    {"from": "它就是心心就是法他不是心外面", "to": "就是心心就是法。不是心外面", "priority": 85, "category": "经文整句"},
    {"from": "它就是心心就是法他", "to": "就是心心就是法", "priority": 85, "category": "经文整句"},

    # ─── P85 — 法他尊重的法则 ───
    {"from": "法他尊重的法则是回头认心", "to": "真正的法是回头认心", "priority": 85, "category": "经文整句"},
    {"from": "法他尊重的法则", "to": "真正的法", "priority": 85, "category": "经文整句"},
    {"from": "他尊重的法则", "to": "真正的法", "priority": 85, "category": "经文整句", "warning": "仅在'真正的法是回头认心'语境"},

    # ─── P85 — 我的说法那就是心所限的 ───
    {"from": "我的说法那就是心所限的一个相", "to": "\"我在说法\"那只是心所显现的相", "priority": 85, "category": "禅宗术语"},
    {"from": "我的说法那就是心所限的", "to": "\"我在说法\"那只是心所显现的", "priority": 85, "category": "禅宗术语"},
    {"from": "我的说法那就", "to": "\"我在说法\"那只", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 维持信心 / 法治解 / 完整 ───
    {"from": "他维持信心聊聊法法鲁鲁这是心自见性法治解法", "to": "它唯是心心了了，法法如如，只是心自见心，法自解法", "priority": 85, "category": "经文整句"},

    # ─── P85 — 这意思 / 它是雾 / 它游来游去 ───
    {"from": "可以去安立这意思我们看到", "to": "可以去安立。所以说，我们看到", "priority": 85, "category": "心性见知"},
    {"from": "这意思我们看到", "to": "所以说，我们看到", "priority": 85, "category": "心性见知", "warning": "仅在'可以去安立这意思我们看到'语境"},
    {"from": "山河大地它是雾", "to": "山河大地，是物吧", "priority": 85, "category": "心性见知"},
    {"from": "它是雾当然是物", "to": "是物吧，当然是物", "priority": 85, "category": "心性见知"},

    # ─── P85 — 它游来游去造影的心 ───
    {"from": "但是影像它游来游去造影的心", "to": "但是影像有来有去，造影的这颗心", "priority": 85, "category": "禅宗术语"},
    {"from": "影像它游来游去", "to": "影像有来有去", "priority": 85, "category": "禅宗术语"},
    {"from": "他不曾游来游去", "to": "不曾有来有去", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 一个佛球 / 佛求 (在 v6.1 误用了"做了的佛球") ───
    # 已在 P90 处理

    # ─── P85 — 它是私 → 是实 ───
    {"from": "一物它是私有的", "to": "一物是实有的", "priority": 85, "category": "禅宗术语"},
    {"from": "它是私有的", "to": "是实有的", "priority": 85, "category": "禅宗术语", "warning": "仅在'一物是实有的'语境"},

    # ─── P85 — 因为他的心会自然 ───
    {"from": "因为他的心会自然", "to": "因为它的性会自然", "priority": 85, "category": "心性见知"},
    {"from": "因为他的心", "to": "因为它的性", "priority": 85, "category": "心性见知", "warning": "仅在'它的性会自然起用'语境"},

    # ─── P85 — 他这是我们 / 它这是我们 自性/心 ───
    {"from": "去世间享乐他这是我们自性", "to": "去世间享乐，只是我们自性", "priority": 85, "category": "心性见知"},
    {"from": "享乐他这是我们", "to": "享乐，只是我们", "priority": 85, "category": "心性见知"},

    # ─── P85 — 不是说要把筏去空 ───
    {"from": "不是说要把筏去空掉", "to": "不是说要把法给空掉", "priority": 85, "category": "经文整句"},
    {"from": "要把筏去空掉", "to": "要把法给空掉", "priority": 85, "category": "经文整句"},
    {"from": "把筏去空掉", "to": "把法给空掉", "priority": 85, "category": "经文整句"},
    {"from": "筏去空掉了", "to": "法给空掉了", "priority": 85, "category": "经文整句"},

    # ─── P85 — 那就是本来无一物 ───
    {"from": "从梵文翻译过来那就是本来无一物", "to": "从梵文翻译过来，即是本来无一物", "priority": 85, "category": "经文整句"},
    {"from": "翻译过来那就是本来", "to": "翻译过来，即是本来", "priority": 85, "category": "经文整句"},

    # ─── P85 — 也不利于法 ───
    {"from": "也不利于法不成一物", "to": "也不立一法，不成一物", "priority": 85, "category": "经文整句"},
    {"from": "不利于法", "to": "不立一法", "priority": 85, "category": "经文整句", "warning": "仅在'不立一法，不成一物'语境"},

    # ─── P85 — 讲一个妙用又这 ───
    {"from": "讲一个妙用又这是从不空", "to": "讲一个妙用、妙有，是从不空", "priority": 85, "category": "经文整句"},
    {"from": "妙用又这是", "to": "妙用、妙有，是", "priority": 85, "category": "经文整句"},

    # ─── P85 — 这是六祖 / 留住 ───
    {"from": "本来无一物它是留住在告诉", "to": "\"本来无一物\"，是六祖在告诉", "priority": 85, "category": "经文整句"},
    {"from": "它是留住在告诉", "to": "是六祖在告诉", "priority": 85, "category": "经文整句"},

    # ─── P85 — 真正地见佛 ───
    {"from": "他只是在真正的见到见佛", "to": "只是在真正地见佛", "priority": 85, "category": "心性见知"},
    {"from": "真正的见到见佛", "to": "真正地见佛", "priority": 85, "category": "心性见知"},
    {"from": "的见到见佛", "to": "地见佛", "priority": 85, "category": "心性见知", "warning": "仅在'真正地见佛'语境"},

    # ─── P85 — 见月须忘指 ───
    {"from": "见月须望子", "to": "见月须忘指", "priority": 85, "category": "禅宗术语"},  # may exist
    {"from": "制约的一个受制", "to": "指月的一根手指", "priority": 85, "category": "禅宗术语"},  # may exist

    # ─── P85 — 头脑记住的 都是 ───
    {"from": "都是我们自己耳朵听来的头脑记住的", "to": "都是我们自己耳朵听来的、头脑记住的", "priority": 85, "category": "其他"},

    # ─── P85 — 即使是求个无所求 ───
    {"from": "只是是求个无所求", "to": "即使是求个\"无所求\"", "priority": 85, "category": "心性见知"},
    {"from": "只是是求个", "to": "即使是求个", "priority": 85, "category": "心性见知", "warning": "v6.1 把'即使'换成'只是'后此句受影响，需还原"},
    {"from": "无求皆乐只是是求", "to": "无求皆乐。即使是求", "priority": 85, "category": "心性见知"},

    # ─── P85 — 接受/接入 → 见如来 ───
    {"from": "是人行邪道不能接入了", "to": "是人行邪道，不能见如来", "priority": 85, "category": "经文整句"},
    {"from": "不能接入了", "to": "不能见如来", "priority": 85, "category": "经文整句"},  # may exist

    # ─── P85 — 此法语 → 这个话语 ───
    {"from": "向外在抓取此法语", "to": "向外在抓取这个话语", "priority": 85, "category": "心性见知"},
    {"from": "抓取此法语", "to": "抓取这个话语", "priority": 85, "category": "心性见知"},
    {"from": "此法语听这个道理", "to": "这个话语，听这个道理", "priority": 85, "category": "心性见知"},

    # ─── P85 — 当见我是个人 ───
    {"from": "当见我是个人是个说法者", "to": "当见\"我\"是一个人、一个说法者", "priority": 85, "category": "心性见知"},
    {"from": "当见我是个人", "to": "当见\"我\"是一个人", "priority": 85, "category": "心性见知"},

    # ─── P85 — 万法都成了一个旺 ───
    {"from": "一切万法都成了一个旺就是说真心无体", "to": "一切万法都成了一个妄。祖师说，\"真心无体\"", "priority": 85, "category": "经文整句"},
    {"from": "一切万法都成了一个旺", "to": "一切万法都成了一个妄", "priority": 85, "category": "经文整句"},
    {"from": "都成了一个旺", "to": "都成了一个妄", "priority": 85, "category": "经文整句"},
    {"from": "一个旺就是说", "to": "一个妄。祖师说，\"", "priority": 85, "category": "经文整句"},

    # ─── P85 — 法亦无法 法即是心 ───
    {"from": "法亦无法法即是心就是说我们在", "to": "法亦无法，法即是心。祖师说，我们", "priority": 85, "category": "经文整句"},
    {"from": "法即是心就是说我们", "to": "法即是心。祖师说，我们", "priority": 85, "category": "经文整句"},
    {"from": "法即是心就是说", "to": "法即是心。祖师说，", "priority": 85, "category": "经文整句"},

    # ─── P85 — 这句话他虽然 ───
    {"from": "这句话他虽然说是", "to": "这句偈，虽然说是", "priority": 85, "category": "经文整句"},
    {"from": "这句话他虽然", "to": "这句偈，虽然", "priority": 85, "category": "经文整句"},
    {"from": "句话他虽然", "to": "句偈，虽然", "priority": 85, "category": "经文整句"},

    # ─── P85 — 心性相印 + 心心相印 (一般) ───
    {"from": "心心相印的发", "to": "心心相印的法。", "priority": 85, "category": "禅宗术语"},
    {"from": "心心相印的发这个无法", "to": "心心相印的法。这个\"无法\"", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 法本自空 ───
    {"from": "心心相印的法这个无法他不是说", "to": "心心相印的法。这个\"无法\"，不是说", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 在心上不立一个法界 ───
    {"from": "在心上不立一个法界在那个无法之处", "to": "在心上不立一个法见，在无法之处", "priority": 85, "category": "经文整句"},
    {"from": "不立一个法界在那个", "to": "不立一个法见，在", "priority": 85, "category": "经文整句"},
    {"from": "一个法界在那个无法", "to": "一个法见，在无法", "priority": 85, "category": "经文整句"},
    {"from": "法界在那个无法之处", "to": "法见，在无法之处", "priority": 85, "category": "经文整句"},

    # ─── P85 — 一个流入 一个显露 ───
    {"from": "本心的一个流入一个显露", "to": "本心的一个流露", "priority": 85, "category": "禅宗术语"},
    {"from": "一个流入一个显露", "to": "一个流露", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 这里祖师讲 无本心 ───
    {"from": "这里祖师讲无本心他", "to": "这里祖师讲\"无本心\"，他", "priority": 85, "category": "经文整句"},
    {"from": "祖师讲无本心他", "to": "祖师讲\"无本心\"，他", "priority": 85, "category": "经文整句"},

    # ─── P85 — 变成两种 → 变成了一种 ───
    {"from": "变成两种可以抓取", "to": "变成了一种可以抓取", "priority": 85, "category": "心性见知"},

    # ─── P85 — 不去执着 一个本心 的 一个下 ───
    {"from": "也不去执着能知能觉的一个本心的一个下", "to": "也不执着\"能知能觉的一个本心\"的相", "priority": 85, "category": "禅宗术语"},
    {"from": "能知能觉的一个本心的一个下", "to": "\"能知能觉的一个本心\"的相", "priority": 85, "category": "禅宗术语"},
    {"from": "一个本心的一个下", "to": "一个本心\"的相", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 法如筏喻 ───
    {"from": "金刚经讲法如筏喻也就是过河", "to": "《金刚经》讲\"法如筏喻\"，也就是说过了河", "priority": 85, "category": "典籍"},
    {"from": "讲法如筏喻也就是", "to": "讲\"法如筏喻\"，也就是说", "priority": 85, "category": "典籍"},
    {"from": "法如筏喻也就是过河", "to": "\"法如筏喻\"，也就是说过了河", "priority": 85, "category": "典籍"},

    # ─── P85 — 心中若有求 ───
    {"from": "心中若有求这一念", "to": "心中若有\"求\"这一念", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 凡是 ───
    {"from": "去学一个法门了反而是向外有求", "to": "去学一个法门。凡是向外有求", "priority": 85, "category": "其他"},
    {"from": "法门了反而是向外", "to": "法门。凡是向外", "priority": 85, "category": "其他"},
    {"from": "了反而是向外", "to": "。凡是向外", "priority": 85, "category": "其他", "warning": "仅在'去学一个法门。凡是向外有求'语境"},

    # ─── P85 — 不要去把这个心相大众去制作 ───
    {"from": "不要去把这个心相大众去制作", "to": "不要去把这个心相当真执着", "priority": 85, "category": "禅宗术语"},
    {"from": "这个心相大众去制作", "to": "这个心相当真执着", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 它不是断灭 因为他的心 ───
    {"from": "这个时候他不是断灭", "to": "这个时候，不是断灭", "priority": 85, "category": "心性见知"},

    # ─── P85 — 真法不是求来的 它是我们 ───
    {"from": "真法它不是求来的它是我们本来就有即使", "to": "真法不是求来的，它是我们本来就有，只是", "priority": 85, "category": "禅宗术语"},
    {"from": "真法它不是求来的", "to": "真法不是求来的", "priority": 85, "category": "禅宗术语"},
    {"from": "它是我们本来就有即使", "to": "它是我们本来就有，只是", "priority": 85, "category": "禅宗术语"},
    {"from": "本来就有即使我们", "to": "本来就有，只是我们", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 不认得他不是他 ───
    {"from": "我们自己不认得他不是他", "to": "我们自己不认得它，不识它", "priority": 85, "category": "心性见知"},
    {"from": "不认得他不是他", "to": "不认得它，不识它", "priority": 85, "category": "心性见知"},
    {"from": "他不是他但是", "to": "它不识它。但是", "priority": 85, "category": "心性见知", "warning": "仅在'不识它'语境"},

    # ─── P85 — 文字名相 ───
    {"from": "把这些法的一个文字名下当这两个宝贝", "to": "把这些法的文字、名相当成宝贝", "priority": 85, "category": "禅宗术语"},
    {"from": "文字名下当这两个宝贝", "to": "文字、名相当成宝贝", "priority": 85, "category": "禅宗术语"},
    {"from": "名下当这两个宝贝", "to": "名相当成宝贝", "priority": 85, "category": "禅宗术语"},
    {"from": "记了一大堆的名相", "to": "记了一大堆的名相", "priority": 85, "category": "禅宗术语"},  # no-op

    # ─── P85 — 这是 / 即使 多场景 ───
    {"from": "只是平常只是如是", "to": "只是平常，只是如是", "priority": 85, "category": "其他"},

    # ─── P85 — 没有处所那个才是 ───
    {"from": "因为自性他没有处处", "to": "因为自性，它没有处所", "priority": 85, "category": "心性见知"},  # may exist

    # ─── P85 — 没有 一物 / 一法 ───
    {"from": "没有一物可以执着没有一物可以安立", "to": "没有一物可以去执着，没有一物可以去安立", "priority": 85, "category": "心性见知"},

    # ─── P85 — 大波涅盘 / 大般涅槃 ───
    {"from": "他在大波涅盘经上说过", "to": "他在《大般涅槃经》上说过", "priority": 85, "category": "典籍"},  # may exist

    # ─── P85 — 在中动了 → 在振动了 ───
    {"from": "就变成了一堆声波在中动了", "to": "就变成了一堆声波在振动了", "priority": 85, "category": "禅宗术语"},
    {"from": "声波在中动了", "to": "声波在振动了", "priority": 85, "category": "禅宗术语"},
    {"from": "在中动了你", "to": "在振动了。你", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 把做事当作 / 把祖师当作 ───
    {"from": "你把做事当作在说法的人", "to": "你把祖师当作在说法的人", "priority": 85, "category": "祖师名"},
    {"from": "做事当作在说法", "to": "祖师当作在说法", "priority": 85, "category": "祖师名"},

    # ─── P85 — 这个能说队列 → 能所对立 ───
    {"from": "这个能说队列那正是轮回的一个", "to": "这个能所对立，那正是轮回的一个根", "priority": 85, "category": "心性见知"},
    {"from": "这个能说队列", "to": "这个能所对立", "priority": 85, "category": "心性见知"},
    {"from": "能说队列", "to": "能所对立", "priority": 85, "category": "心性见知"},

    # ─── P85 — 轮回的一个根 (补齐缺失的"根") ───
    {"from": "那正是轮回的一个佛陀", "to": "那正是轮回的一个根。佛陀", "priority": 85, "category": "禅宗术语"},
    {"from": "轮回的一个佛陀", "to": "轮回的一个根。佛陀", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 把手指头在当中月亮 ───
    {"from": "用手指头在当中月亮", "to": "把手指头当真月亮", "priority": 85, "category": "禅宗术语"},
    {"from": "手指头在当中月亮", "to": "手指头当真月亮", "priority": 85, "category": "禅宗术语"},
    {"from": "在当中月亮", "to": "当真月亮", "priority": 85, "category": "禅宗术语", "warning": "仅在'把手指头当真月亮'语境"},

    # ─── P85 — 闻声接过 / 即过 ───
    {"from": "闻声接过都是", "to": "闻声即过，都是", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 把这个无常的声音和响动去当做了永恒 ───
    {"from": "把这个无常的声音和响动去当做了永恒的自信", "to": "把这个无常的声音和响动当作了永恒的自性", "priority": 85, "category": "心性见知"},
    {"from": "声音和响动去当做了永恒的自信", "to": "声音和响动当作了永恒的自性", "priority": 85, "category": "心性见知"},
    {"from": "去当做了永恒的自信", "to": "当作了永恒的自性", "priority": 85, "category": "心性见知"},
    {"from": "去当做了永恒", "to": "当作了永恒", "priority": 85, "category": "心性见知", "warning": "仅在'当作了永恒的自性'语境"},

    # ─── P85 — 自性他本无声无响 ───
    {"from": "但是自信他本无声无响", "to": "但是自性本无声无响", "priority": 85, "category": "心性见知"},
    {"from": "自信他本无声无响", "to": "自性本无声无响", "priority": 85, "category": "心性见知"},

    # ─── P85 — 已经离开了本心 ───
    {"from": "早已经离开了本心立刻了自信", "to": "早已经离开了本心，离开了自性", "priority": 85, "category": "心性见知"},
    {"from": "离开了本心立刻了自信", "to": "离开了本心，离开了自性", "priority": 85, "category": "心性见知"},
    {"from": "立刻了自信", "to": "离开了自性", "priority": 85, "category": "心性见知", "warning": "仅在'离开了本心，离开了自性'语境"},

    # ─── P85 — 那就是在着想 ───
    {"from": "那就是在着想那就是在取经", "to": "那就是在着相，那就是在取境", "priority": 85, "category": "心性见知"},
    {"from": "就是在着想", "to": "就是在着相", "priority": 85, "category": "心性见知"},
    {"from": "在取经那就", "to": "在取境，那就", "priority": 85, "category": "心性见知"},

    # ─── P85 — 当我一个字一立起来 ───
    {"from": "当我的字一立起来", "to": "当\"我\"这个字一立起来", "priority": 85, "category": "心性见知"},
    {"from": "我的字一立起来", "to": "\"我\"这个字一立起来", "priority": 85, "category": "心性见知"},

    # ─── P85 — 给自己安一个我 ───
    {"from": "却硬要把给自己安一个我", "to": "却硬要给自己安一个我", "priority": 85, "category": "心性见知"},
    {"from": "硬要把给自己安", "to": "硬要给自己安", "priority": 85, "category": "心性见知"},

    # ─── P85 — 那都是魔窟 ───
    {"from": "有一个我可求那都是魔窟", "to": "有一个我可求，那都是魔窟", "priority": 85, "category": "心性见知"},
    {"from": "魔窟有处可住那就是牢笼", "to": "魔窟；有处可住，那即是牢笼", "priority": 85, "category": "心性见知"},
    {"from": "那就是牢笼", "to": "那即是牢笼", "priority": 85, "category": "心性见知", "warning": "仅在'有处可住那即是牢笼'语境"},

    # ─── P85 — 哪个才是真正的你 ───
    {"from": "没有处处哪个才是真正的你", "to": "没有处所，那个才是真正的你", "priority": 85, "category": "心性见知"},
    {"from": "哪个才是真正的你", "to": "那个才是真正的你", "priority": 85, "category": "心性见知"},

    # ─── P85 — 这是 → 只是 (在 X 的 X 短语中) ───
    {"from": "他只是写言语", "to": "他也只是闲言语", "priority": 85, "category": "禅宗术语"},
    {"from": "祖师他的说法他也只是写言语", "to": "祖师他在说法，他也只是闲言语", "priority": 85, "category": "禅宗术语"},
    {"from": "祖师他的说法他也", "to": "祖师他在说法，他也", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 这是 / 即使 在结尾段 ───
    {"from": "那么这两个字逍遥两个字", "to": "那\"逍遥\"两个字", "priority": 85, "category": "其他"},
    {"from": "再说一这个逍遥那这两个字", "to": "再说一个\"逍遥\"，那\"逍遥\"两个字", "priority": 85, "category": "其他"},

    # ─── P85 — 因为它的性 ───
    {"from": "这个本来无一物他不是在说什么都没有", "to": "这个\"本来无一物\"，不是在说什么都没有", "priority": 85, "category": "经文整句"},

    # ─── P85 — 何处有尘埃 系列已有，补 起心 ───
    {"from": "都是从我们新的分别当中", "to": "都是从我们心的分别当中", "priority": 85, "category": "心性见知"},
    {"from": "我们新的分别", "to": "我们心的分别", "priority": 85, "category": "心性见知", "warning": "仅在'心的分别中所产生'语境"},

    # ─── P85 — 这一份逍遥他也 ───
    {"from": "这一份逍遥他也不是去外面", "to": "这一份逍遥，也不是去外面", "priority": 85, "category": "禅宗术语"},
    {"from": "这一份逍遥他也", "to": "这一份逍遥，也", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 法无拘束的一种 自在 ───
    {"from": "是法无拘束的一种主张当", "to": "法无拘束的一种自在。当", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 何须还再 ───
    {"from": "言语道断心行出面所以何须", "to": "言语道断，心行处灭。所以何须", "priority": 85, "category": "禅宗术语"},

    # ─── P85 — 善知识同行 / 同修 ───
    {"from": "好我们今天先学习到这里与善知识同行吉祥如意", "to": "好，我们今天先学习到这里。善知识同修，吉祥如意", "priority": 85, "category": "欢迎"},

    # ─── P85 — 在这个时候 ───
    {"from": "在这个时候有一位学人他在问祖师", "to": "在这个时候，有一位学人，他在问祖师", "priority": 85, "category": "其他"},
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
    existing = {r['from'] for r in dict_data['rules']}

    added = 0; skipped = 0
    for r in NEW_RULES:
        if r['from'] in existing:
            skipped += 1
            continue
        dict_data['rules'].append(r)
        existing.add(r['from'])
        added += 1

    dict_data['meta']['version'] = '6.2'
    dict_data['meta']['date'] = '2026-05-25'
    dict_data['meta']['total_entries'] = len(dict_data['rules'])
    dict_data['meta']['changelog'].append({
        "version": "6.2",
        "date": "2026-05-25",
        "note": (
            f"L7 二轮精修 — 删除 v6.0 误伤规则后，L7 ASR 真实文本暴露新残差。"
            f"补充 {added} 条精准规则：主持/祖师/这是啊/中文（被宗门覆盖）/即是迷/即是妄/"
            "维持信心了了/法他不知法/法即是心/能所对立/无所得/见月须忘指/牢笼/野鹤/逍遥论。"
        )
    })

    DICT_PATH.write_text(
        json.dumps(dict_data, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )
    print(f"✓ 词典已升级到 v{dict_data['meta']['version']}")
    print(f"  新增规则：{added} 条（跳过 {skipped} 条已存在）")
    print(f"  总规则数：{dict_data['meta']['total_entries']}")

if __name__ == '__main__':
    main()

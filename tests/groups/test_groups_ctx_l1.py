"""M7 块 D：L1 规则引擎。自造数据；真书数据上的质量归 research/m7/ctx/lab.py 与 eval，不进测试。"""
import random
from pathlib import Path

import pytest

from open_guji_cv.groups.ctx_l1 import CtxL1Backend
from open_guji_cv.groups.protocol import JudgeInput, window_from_text
from open_guji_cv.groups.registry import GROUPS
from open_guji_cv.utils.ji_yi_si_clf import classify

ROOT = Path(__file__).resolve().parents[2]


def _backend(tmp_path, body: str, members=None):
    p = tmp_path / "rules.yaml"
    p.write_text("schema: ctx_l1/1\ngroup: t\n" + body, encoding="utf-8")
    return CtxL1Backend(p, members)


def test_abstain_when_no_rule(tmp_path):
    be = _backend(tmp_path, "rules:\n  - {id: a, char: 日, re: '月十◎'}\n")
    assert be.decide("乾隆", "之後")[:2] == (None, "abstain:ctx_l1")


def test_hit_and_conflict_and_veto(tmp_path):
    be = _backend(tmp_path, """rules:
  - {id: d, char: 日, re: '月[十一]{1,2}◎'}
  - {id: q, char: 曰, re: '月十◎'}
  - {id: v, char: null, re: '禁◎'}
""")
    assert be.decide("二月十一", "奉") == ("日", "agree", ["d"])        # q 要求「月十◎」，这里月十一◎不命中
    ch, why, ids = be.decide("二月十", "奉")                              # d、q 同时命中且给不同字
    assert ch is None and why == "disagree:ctx_l1" and set(ids) == {"d", "q"}
    assert be.decide("禁", "x")[:2] == (None, "abstain:veto:v")


def test_unknown_cell_not_matched_across(tmp_path):
    be = _backend(tmp_path, "rules:\n  - {id: a, char: 日, re: '月十◎'}\n")
    assert be.decide("月□", "")[0] is None            # □（未知字）不能被当成「十」


def test_rejects_bad_files(tmp_path):
    with pytest.raises(ValueError):
        _backend(tmp_path, "rules:\n  - {id: a, char: 日, re: '月十'}\n")                          # 缺 ◎
    with pytest.raises(ValueError):
        _backend(tmp_path, "rules:\n  - {id: a, char: 日, re: '◎'}\n  - {id: a, char: 曰, re: '◎'}\n")   # id 重复
    with pytest.raises(ValueError):
        _backend(tmp_path, "rules:\n  - {id: a, char: 己, re: '◎'}\n", members=frozenset("日曰"))      # 字不在组内


def test_judge_uses_window_and_members(tmp_path):
    be = _backend(tmp_path, "rules:\n  - {id: a, char: 日, re: '月十◎'}\n")
    cell = JudgeInput(id="c", ref=None, window=window_from_text("二月十", "奉"))
    v = be.judge(GROUPS["ry"], cell)
    assert (v.char, v.via, v.why) == ("日", "ctx_l1", "agree")


@pytest.mark.parametrize("g", ["jys", "ry", "rr", "ly", "dt", "wj", "zh", "yh", "xz", "wyu", "yt", "rm",
                               "mz", "yr", "zy", "sb", "js", "em", "fc", "mb", "yz", "guan", "hou", "liang", "zw", "wu"])
def test_shipped_rules_load_and_stay_in_group(g):
    from open_guji_cv.groups.registry import FLOW_GROUPS
    spec = FLOW_GROUPS[g]
    be = CtxL1Backend(ROOT / spec.config_dir / "rules.yaml", spec.members)
    assert be.group == g and be.fingerprint


def test_jys_legacy_is_unchanged_when_no_extra_rule(tmp_path):
    """收编 `classify` 后行为逐格不变：只挂 legacy、不挂新规则时，与 classify 对拍（随机拼出的上下文）。"""
    be = _backend(tmp_path, "legacy: open_guji_cv.utils.ji_yi_si_clf:classify\nrules: []\n")
    rnd = random.Random(7)
    pool = list("甲乙丙丁戊庚辛壬癸子丑寅卯辰午未申酉戌亥而業既不得經矣佚亡自克以見說意爲有日月年熙治歷隆然後□") + list("一二三四五六七")
    for _ in range(3000):
        left = "".join(rnd.choice(pool) for _ in range(rnd.randint(0, 6)))
        right = "".join(rnd.choice(pool) for _ in range(rnd.randint(0, 6)))
        ch, rule = classify(left, right)
        got = be.decide(left, right)
        assert got[0] == ch and (got[1] == "agree") == bool(ch)


def test_jys_shipped_rules_are_superset_of_legacy():
    """上线的 jys 规则只在 legacy 弃权时才新给字；legacy 给了字的格，要么一致要么因冲突弃权（不得改成另一个字）。"""
    spec = GROUPS["jys"]
    be = CtxL1Backend(ROOT / spec.config_dir / "rules.yaml", spec.members)
    rnd = random.Random(11)
    pool = list("甲乙丙丁戊庚辛壬癸子丑寅卯辰午未申酉戌亥而業既不得經矣佚亡自克以見說意爲有稱先屬在言引別編全入改日月年熙治歷隆然後□")
    for _ in range(3000):
        left = "".join(rnd.choice(pool) for _ in range(rnd.randint(0, 5)))
        right = "".join(rnd.choice(pool) for _ in range(rnd.randint(0, 5)))
        old, _r = classify(left, right)
        new = be.decide(left, right)[0]
        if old:
            assert new in (old, None)


# L1 规则表：每条各取一个有代表性的词，防规则被改坏；也要有「两可词必须弃权」的反例。两批并成一张参数表，
# 批次放第一列（用例 id 以批次开头）：
# 第三批形近组（论諭／大太／問間／曾會／遺還）起各批。
_RULES_BATCH3 = [
    ("ly", "孔子", "語二十篇", "論"), ("ly", "欽奉", "旨", "諭"), ("ly", "曉", "天下", "諭"),
    ("ly", "傳", "知之欽此", None), ("ly", "通", "知之欽此", None),                 # 通諭／傳諭：不给字
    ("dt", "易", "極圖說", "太"), ("dt", "主持", "過", None), ("dt", "官至", "常博士", None),   # 太過、太常／大常：不给字
    ("dt", "經", "學衍義", "大"), ("dt", "宋", "祖皇帝", "太"),
    ("wj", "中", "有訛字", "間"), ("wj", "學", "答", "問"), ("wj", "後去其", "而存其答", None),
    ("zh", "穿鑿附", "", "會"), ("zh", "", "鞏南豐人", "曾"), ("zh", "陳", "同撰", None),
    ("yh", "補", "", "遺"), ("yh", "召", "朝", "還"), ("yh", "以", "其舊", None),
    # 第四批：象彖／王玉／圓圖。彖傳象傳、玉篇／帝王篇、方圓等两可词必须弃权。
    ("xz", "易", "數論", "象"), ("xz", "取", "於天", "象"), ("xz", "孔子", "傳", None), ("xz", "諸卦", "言利涉", None),
    ("wyu", "魏", "弼", "王"), ("wyu", "浙江吳", "墀家藏本", "玉"), ("wyu", "應帝", "篇", "王"), ("wyu", "", "篇", None),
    # 王玉 2026-10-26 收窄：宋玉、金代王姓、李白王維 等反例
    ("wyu", "屈原宋", "九辨招魂", "玉"), ("wyu", "黃華老人金", "庭筠", "王"), ("wyu", "上至李白", "維以至", "王"),
    ("wyu", "愛烏罕霍罕啟齊", "蘇烏爾根", None), ("wyu", "璠字魯", "錢塘人", None), ("wyu", "乃訛玉堂爲", "堂頗有", None),
    ("wyu", "姑蘇吳", "臺名也", None), ("wyu", "採進本宋", "質撰", "王"), ("wyu", "採進本明陳", "輝撰", None),
    ("yt", "於河", "洛書", "圖"), ("yt", "", "轉", "圓"), ("yt", "渾", "", "圓"), ("yt", "六十四卦", "圖分配", None),
    # 第五批：蔡傳／王宗傳／太傳／草本等两可词必须不给傅或本以外的字；傅寅、草木蟲魚、兩面等才给。
    ("fc", "宋", "寅撰", "傅"), ("fc", "書", "會選", None), ("fc", "", "", None),
    ("mb", "毛詩草", "蟲魚疏", "木"), ("mb", "毛詩草", "考", None),
    ("em", "南", "設主于戸内", "面"), ("em", "六十四", "加之", None),
]
# 日曰（ry）＋日目（rm）A24 2026-10-24 的 L1 规则修订（原 test_groups_ry_verify.py::test_ry_rm_rules_1024）。
_RULES_RY_RM_1024 = [
    ("ry", "分十八門又分子", "四百九十有四", None), ("ry", "釐爲子", "以理其緒", None),       # 子目
    ("ry", "侍孔子坐子", "參先王有至德", "曰"),
    ("ry", "語見黄氏", "鈔故今之所錄", None), ("ry", "讀易", "鈔", "日"),
    ("ry", "名字爵號", "月及會之類", None), ("ry", "論語義疏", "本尙有全帙", None),
    ("ry", "萬厯乙卯", "序言夫子", None), ("ry", "辛巳", "奉", "日"),
    ("ry", "故", "干祿其例", None),
    ("ry", "曲禮曰喪事先遠", "註曰葬與練祥", None), ("ry", "曰易", "書曰詩", "曰"),
    ("rm", "侍孔子坐子", "句下註曰", None), ("rm", "而改題", "五經名實", None), ("rm", "故名", "孔義", None),
    ("rm", "別標他", "一兩字", None), ("rm", "擬題數", "有單句題", None), ("rm", "分別爲十九", "久無傳本", None),
    ("rm", "四庫全書總", "", "目"), ("rm", "存", "", "目"), ("rm", "終", "", "日"), ("rm", "", "月之行", "日"),
    ("rm", "談一", "月令夏小正", None), ("rm", "下曰素", "曰藉", None),
]


@pytest.mark.parametrize("batch,g,left,right,want",
                         [("batch3", *c) for c in _RULES_BATCH3] + [("ry_rm_1024", *c) for c in _RULES_RY_RM_1024])
def test_l1_rules_table(batch, g, left, right, want):
    spec = GROUPS[g]
    be = CtxL1Backend(ROOT / spec.config_dir / "rules.yaml", spec.members)
    assert be.decide(left, right)[0] == want


def test_real_symbol_in_window_is_not_target(tmp_path):
    """特殊符号设计 4.4：规则里的 ◎ 是目标位；邻格放行的字真是符号 ◎ 时不许被当成目标位。"""
    be = _backend(tmp_path, "rules:\n  - {id: a, char: 日, re: '月十◎'}\n")
    assert be.decide("月十", "")[0] == "日"
    assert be.decide("月十◎之", "")[0] is None        # 左窗里的真 ◎ 不是目标位


# 嗚鳴（全唐文 2026-11-13）：嗚呼／嗚咽／喑嗚 给嗚；雞鳴、鳴鑾、自鳴 给鳴；两可词必须弃权。
@pytest.mark.parametrize("left,right,want", [
    ("", "呼哀哉", "嗚"), ("", "乎", "嗚"), ("", "咽不能言", "嗚"), ("泣", "咽", "嗚"), ("喑", "，", "嗚"),
    ("雞", "而起", "鳴"), ("", "鑾", "鳴"), ("風自", "。", "鳴"), ("寒蟬", "樹間", "鳴"), ("", "鳥", "鳴"),
    ("蕭瑟", "呼哀哉", "嗚"), ("之鶴", "呼衷哉", "嗚"), ("寒鐘", "乎", "嗚"),
    ("悲", "。", None), ("", "於天下", None), ("天下", "", None),
])
def test_wu_ming_rules(left, right, want):
    from open_guji_cv.groups.registry import FLOW_GROUPS
    spec = FLOW_GROUPS["wu"]
    be = CtxL1Backend(ROOT / spec.config_dir / "rules.yaml", spec.members)
    assert be.decide(left, right)[0] == want

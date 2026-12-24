"""12-22 三国志己已巳错放回归（CV3 补筛 34 格里 29 格真错，CV4 复核）：规则不再认错，保留的规则样例仍中。
上下文取 feedback.wenyi.context（夹注读序）各 6 字；格号为三国志 main 包格号。"""
import pytest

from open_guji_cv.groups.ctx_l1 import CtxL1Backend
from open_guji_cv.utils import ji_yi_si_clf as clf
from pathlib import Path

RULES = Path(__file__).resolve().parents[2] / "config" / "groups" / "jys" / "rules.yaml"
L1 = CtxL1Backend(RULES, "己已巳")


def l1(left, right):
    return L1.decide(left, right)[0]


# (格号, 前文, 后文, 真字)
WU_JI = [  # 戊己校尉／戊己日／戊己土：旧规则「前天干→巳」判成巳
    ("01:192:1:8b", "而王黃龍以戊", "日見七月四日", "己"),
    ("01:192:3:20a", "厥應麒麟以戊", "日至厥應聖人", "己"),
    ("01:224:8:16", "西域遂通置戊", "校尉三月乙丑", "己"),
    ("06:124:8:3", "悉共㑹聚於戊", "校尉及長吏治", "己"),
    ("07:47:7:20", "内侯拜西域戊", "校尉數嵗徴還", "己"),
    ("10:162:7:3a", "北到車師界戊", "校尉所治髙昌", "己"),
    ("18:145:4:19", "㑹無異六月戊", "土行正王既不", "己"),
]
JI_OBJ = [  # 己作宾语：旧规则「已+不有稱…」「已經类(故/非)」判成已
    ("01:138:3:9b", "命制王室身非", "有豈敢自私遂", "己"),
    ("11:127:2:14a", "可也若謂兼為", "言可謂未達其", "己"),
    ("13:145:6:11a", "為懿感曹仲附", "不一豈爽與相", "己"),
    ("14:119:6:1", "何能悉中獨當", "有以傷拒衆意", "己"),
    ("18:59:4:5", "人専以正義夫", "不如禮則人不", "己"),
    ("18:60:2:16", "恪知遜以此嫌", "故遂廣其理而", "己"),
    ("18:78:4:7a", "守與戰何可矜", "有餘晏然無戚", "己"),
    ("12:122:8:19a", "成闇得臣之益", "故殺之以重敗", "己"),
    ("14:194:7:1b", "白妖言事由於", "非府君罪吏上", "己"),
]


@pytest.mark.parametrize("cid,left,right,truth", WU_JI)
def test_wuji_is_ji_not_si(cid, left, right, truth):
    assert clf.classify(left, right)[0] == truth, cid
    assert l1(left, right) == truth, cid


@pytest.mark.parametrize("cid,left,right,truth", JI_OBJ)
def test_ji_object_not_misjudged_yi(cid, left, right, truth):
    assert l1(left, right) != "已", cid      # 不再放行成已（None＝交文意／送审）


def test_odd_stem_only_excludes_si():
    for g in "甲丙庚壬":
        assert clf.classify("某年" + g, "年")[0] != "巳"     # 甲巳、丙巳、庚巳、壬巳不是干支
    assert clf.classify("甲", "死")[0] != "巳"
    for g in "乙丁辛癸":
        assert clf.classify("某年" + g, "年") == ("巳", "干支:前天干")
    assert clf.classify("魏文帝黃初七年丁", "帝崩于嘉福殿")[0] == "巳"      # 01:239:3:14 丁巳帝崩，巳对


def test_kept_rules_still_fire():          # 三国志放行样例：这些规则 ≥26 格零错，保留
    assert clf.classify("文", "經") == ("已", "搭配:已經类")
    assert clf.classify("人", "矣") == ("已", "搭配:已經类")
    assert clf.classify("不得", "")[0] == "已"
    assert clf.classify("業", "")[0] == "已"
    assert clf.classify("自", "")[0] == "己"
    assert clf.classify("於是", "久")[0] == "已"
    assert clf.classify("此亦而", "")[0] == "已"
    assert clf.classify("謂", "故")[0] != "已"      # 已故/已非不再由 L1 规则放行
    assert clf.classify("謂", "非")[0] != "已"


def test_geng_si_bian_book_title():           # 殿本总目 ZM 12-22：《庚巳編》两格的巳是对的，不能被「庚后排除巳」退掉
    assert clf.classify("明陸粲庚", "編")[0] == "巳"
    assert clf.classify("明陸粲庚", "编")[0] == "巳"
    assert l1("明陸粲庚", "編六卷") == "巳"
    assert clf.classify("某年庚", "年")[0] != "巳"        # 庚巳 不是干支，书名之外照旧排除

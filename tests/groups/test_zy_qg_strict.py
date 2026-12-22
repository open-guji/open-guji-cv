"""12-22 zy 千干：文意弃权的已放行格降审（review_abstain_chars）＋固定搭配规则。三国志千干放行 978 格通读 ≥7 错。"""
from pathlib import Path

from test_group_flow import Rec
from open_guji_cv.groups.flow import FlowConfig
from open_guji_cv.groups.ctx_l1 import CtxL1Backend
from open_guji_cv.groups import GROUPS
from open_guji_cv.groups.flow import group_flow_pass
from open_guji_cv.groups.protocol import GroupVerdict

RULES = Path(__file__).resolve().parents[2] / "config" / "groups" / "zy" / "rules.yaml"


def test_spec_only_qian_gan():
    f = GROUPS["zy"].flow
    assert f.review_abstain_chars == frozenset("千干") and not f.review_abstain


def test_abstain_demotes_qian_gan_but_not_zi_yu(monkeypatch):
    from open_guji_cv.groups import flow
    monkeypatch.setattr(flow, "_solve", lambda name, g, r, *a, **k: GroupVerdict(None, via=name))
    recs = {c: Rec(c, c, True, "match_ref", "match") for c in "千干子于"}
    mid = lambda i: Rec(f"m{i}", "中", True, "match_ref", "match")
    seq = []
    for i, c in enumerate("千干子于"):
        seq += [mid(i), recs[c]]
    group_flow_pass(seq + [mid(9)], {}, lambda cid: [], lambda r: False, FlowConfig(groups=("zy",)))
    assert not recs["千"].admit and "group_flow_abstain" in recs["千"].doubts
    assert not recs["干"].admit and "group_flow_abstain" in recs["干"].doubts
    assert recs["子"].admit and recs["于"].admit            # 子于不动（三国志抽 251 格零错）


L1 = CtxL1Backend(RULES, "于千子干")
CASES = [  # 三国志放行格，上下文取夹注读序
    ("千", "增秩中二", "石太祖征"), ("千", "并前三", "五百户薨"), ("千", "邑并前二", "七百户琬"), ("千", "官者始有", "夫長百夫"),
    ("干", "天下", "戈未戢"), ("干", "昔舜舞", "戚而有苗"), ("干", "景元中也", "寳云吕安"), ("干", "驚懼遂反", "寳晉紀曰"),
    ("干", "孝㢘為發", "長魏畧曰"), ("干", "所謂無比", "之親而受"),
]


def test_fixed_phrases():
    for ch, l, r in CASES:
        assert L1.decide(l, r)[0] == ch, (ch, l, r)


def test_ambiguous_numbers_are_not_ruled():
    for l, r in [("三", "六十里"), ("應募者數", "人"), ("去成都三", "餘里"), ("何", "於南圍"), ("楊", "雖親猶"), ("既敗逃", "井中")]:
        assert L1.decide(l, r)[0] is None, (l, r)

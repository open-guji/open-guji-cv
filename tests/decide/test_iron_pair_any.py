# -*- coding: utf-8 -*-
"""铁证近平手闸的推广 `_iron_near_pair_pass(any_gap=…, ordinal_chars=…)`（CV4 2026-12-22，脉经1 第十二～十五 四格十被 iron 放成干）。
候选分数取自 rc 包 glyph_match 的真值（1:12:2:11 十.999／干.9964 等）；不在 `iron_near_pair_pairs` 里的对也判。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_lanes import _iron_near_pair_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams

P = SeedAdmitParams()
PAIRS = frozenset(frozenset(q) for q in P.iron_near_pair_pairs)
SKIP = frozenset(frozenset(q) for q in ("己已", "己巳", "已巳"))


def _rec(i, ch, channel="iron", prov="iron", admit=True, sub=None):
    return NS(id=i, admit=admit, char=ch, channel=channel if admit else None, provenance=prov if admit else "",
              evidence={"cov": 0.99}, doubts=[], sub=sub)


def _m(*cands):
    return NS(candidates=[list(c) for c in cands])


def _run(cols, mm, amap=None, **kw):
    logs: list = []
    kw.setdefault("any_gap", 0.01)
    kw.setdefault("any_skip", SKIP)
    n = _iron_near_pair_pass(NS(log=logs.append), 3, [NS(chars=c) for c in cols], mm, amap or {}, PAIRS, P.iron_near_pair_gap, None,
                             P.iron_near_pair_ctx_margin, **kw)
    return n, logs


def test_defaults():
    assert P.iron_pair_gap == 0.0 and P.iron_ordinal_hold is True


# 脉经1：十 → 干（放行字干，十 cov 相近）；候选真值（rc 包）
MJ = [("1:12:2:11", "干", [("十", 0.999), ("干", 0.9964)]), ("1:12:3:10", "干", [("十", 0.9981), ("干", 0.9969)]),
      ("1:12:4:11", "干", [("干", 0.9993), ("十", 0.9991)]), ("1:12:5:11", "干", [("十", 0.9994), ("干", 0.999)])]


def test_mj_four_cells_demoted_any_pair():
    cols = [[_rec(i, a)] for i, a, c in MJ]
    mm = {i: _m(*c, ("卜", 0.95)) for i, a, c in MJ}
    n, logs = _run(cols, mm, ordinal_chars="")
    assert n == 4 and logs
    for (i, a, c), col in zip(MJ, cols):
        r = col[0]
        assert (r.admit, r.channel, r.provenance) == (False, None, "")
        assert "iron_near_pair" in r.doubts and r.evidence["iron_near_pair"]["any"] is True
        assert r.evidence["iron_near_pair"]["partner"] == "十"


def test_any_gap_zero_is_off():
    r = _rec("1:12:2:11", "干")
    n, _ = _run([[r]], {r.id: _m(("十", 0.999), ("干", 0.9964))}, any_gap=0.0, ordinal_chars="")
    assert n == 0 and r.admit


def test_second_below_cov_floor_not_counted():
    r = _rec("v:1:1:1", "干")
    n, _ = _run([[r]], {r.id: _m(("干", 0.9990), ("十", 0.9850))}, ordinal_chars="")
    assert n == 0 and r.admit


def test_gap_at_threshold_keeps():
    r = _rec("v:1:1:1", "干")
    n, _ = _run([[r]], {r.id: _m(("干", 0.9990), ("十", 0.9890))}, ordinal_chars="")
    assert n == 0 and r.admit


def test_ref_agrees_with_admit_keeps():
    r = _rec("v:1:1:1", "千")
    n, _ = _run([[r]], {r.id: _m(("干", 0.9990), ("千", 0.9983))}, {r.id: ("千", "equal")}, ordinal_chars="")
    assert n == 0 and r.admit


def test_ref_other_char_demotes():
    r = _rec("v:1:1:1", "干")
    n, _ = _run([[r]], {r.id: _m(("干", 0.9990), ("千", 0.9983))}, {r.id: ("千", "replace")}, ordinal_chars="")
    assert n == 1 and r.evidence["iron_near_pair"]["ref"] == "千"


def test_jiyisi_skipped():
    for a, b in ("己已", "已巳", "己巳"):
        r = _rec("v:1:1:1", a)
        n, _ = _run([[r]], {r.id: _m((a, 0.9990), (b, 0.9985))}, ordinal_chars="")
        assert n == 0 and r.admit, (a, b)


def test_only_iron_machine_admits():
    human = _rec("v:1:1:1", "干", channel="human", prov="human")
    ref = _rec("v:1:1:2", "干", channel="match_ref", prov="match_ref")
    mm = {x.id: _m(("干", 0.999), ("十", 0.9985)) for x in (human, ref)}
    n, _ = _run([[human, ref]], mm, ordinal_chars="")
    assert n == 0 and human.admit and ref.admit


def test_ordinal_position_holds_gan_qian():
    for ch in "干千":
        prev, r = _rec("v:1:1:1", "第", channel="match_ref", prov="match"), _rec("v:1:1:2", ch)
        n, _ = _run([[prev, r]], {r.id: _m((ch, 0.999))}, ordinal_chars="干千", ordinal_prev="第卷")
        assert n == 1 and not r.admit and r.evidence["iron_near_pair"]["ordinal"] is True, ch


def test_ordinal_juan_and_not_ordinal():
    prev, r = _rec("v:1:1:1", "卷", channel="match_ref", prov="match"), _rec("v:1:1:2", "千")
    n, _ = _run([[prev, r]], {r.id: _m(("千", 0.999))}, ordinal_chars="干千", ordinal_prev="第卷")
    assert n == 1
    prev2, r2 = _rec("v:1:1:3", "三", channel="match_ref", prov="match"), _rec("v:1:1:4", "千")
    n2, _ = _run([[prev2, r2]], {r2.id: _m(("千", 0.999))}, ordinal_chars="干千", ordinal_prev="第卷")
    assert n2 == 0 and r2.admit                      # 三千：不是序数位
    r3 = _rec("v:1:1:6", "十")
    prev3 = _rec("v:1:1:5", "第", channel="match_ref", prov="match")
    n3, _ = _run([[prev3, r3]], {r3.id: _m(("十", 0.999))}, ordinal_chars="干千", ordinal_prev="第卷")
    assert n3 == 0 and r3.admit                      # 第十：十照放


def test_defaults_ordinal_only_demotes_mj_cells_and_keeps_other_pairs():
    """缺省配置（any_gap=0，序数位开）：脉经 第＋干 四格退回待审；同样 cov 的千干在非序数位仍放行（不增待审量）。"""
    prev = NS(char="第", id="p", sub=None, admit=False, channel=None, provenance="", doubts=[], evidence={})
    r = _rec("1:12:2:11", "干")
    mm = {r.id: _m(("十", 0.999), ("干", 0.9964))}
    n, _ = _run([[prev, r]], mm, any_gap=0.0, ordinal_chars="干千", ordinal_prev="第卷")
    assert n == 1 and not r.admit and r.evidence["iron_near_pair"]["ordinal"] is True
    r2 = _rec("v:9:9:9", "千")
    n, _ = _run([[r2]], {r2.id: _m(("千", 0.9990), ("干", 0.9985))}, any_gap=0.0, ordinal_chars="干千", ordinal_prev="第卷")
    assert n == 0 and r2.admit


def _kw():
    return dict(any_gap=0.0, ordinal_chars="干千", ordinal_prev="第卷", digit_chars="干", digit_set="一二三四五六七八九")


def test_digit_neighbour_holds_gan_but_not_qian():
    """二／五＋干（原图千，全唐文 040:203:4:13、099:96:7:17）、三十的十被放成干：前或后一格是一至九 → 待审；千不进（三千、千二百是对的）。"""
    d = lambda i, c: NS(char=c, id=i, sub=None, admit=False, channel=None, provenance="", doubts=[], evidence={})
    r = _rec("a", "干"); mm = {r.id: _m(("干", 0.9990), ("千", 0.9984))}
    n, _ = _run([[d("p", "二"), r]], mm, **_kw())
    assert n == 1 and r.evidence["iron_near_pair"]["ordinal"] is True
    r = _rec("b", "干")
    n, _ = _run([[r, d("q", "三")]], {r.id: _m(("干", 0.9990), ("十", 0.9984))}, **_kw())      # 后一格数字
    assert n == 1
    r = _rec("c", "千")
    n, _ = _run([[d("p", "三"), r]], {r.id: _m(("千", 0.9990), ("干", 0.9984))}, **_kw())      # 三千：对
    assert n == 0 and r.admit
    r = _rec("d", "千")
    n, _ = _run([[r, d("q", "二")]], {r.id: _m(("千", 0.9990), ("干", 0.9984))}, **_kw())      # 千二百：对
    assert n == 0 and r.admit


def test_digit_rule_skips_jiazhu_and_far_neighbours():
    d = lambda i, c, sub=None: NS(char=c, id=i, sub=sub, admit=False, channel=None, provenance="", doubts=[], evidence={})
    r = _rec("e", "干")
    n, _ = _run([[d("p", "二", sub="a"), r]], {r.id: _m(("干", 0.9990), ("千", 0.9984))}, **_kw())   # 夹注格不算「紧邻」
    assert n == 0 and r.admit
    r = _rec("f", "干")
    n, _ = _run([[d("p", "相"), r, d("q", "涉")]], {r.id: _m(("干", 0.9990), ("千", 0.9984))}, **_kw())  # 相干：放行
    assert n == 0 and r.admit

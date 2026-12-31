# -*- coding: utf-8 -*-
"""文意（context_layered）高置信越过整理本／机器首选（2026-12-31 用户定）。"""
from __future__ import annotations

from open_guji_cv.products.kinds.recog import AdmitRec
from open_guji_cv.steps import admit_policy as AP
from open_guji_cv.steps import cell_signals as CS


def _sig(*, char="日", ref="曰", lib="日", lay_char="曰", lay_p=0.9993, group="日曰",
         doubts=("near_form",), ruling=None):
    rec = AdmitRec(id="01:112:7:11", slot=11, sub="b", admit=False, char=char, channel=None,
                   doubts=list(doubts), provenance="human" if ruling else "match")
    gm = {"candidates": [[lib, 0.96], [ref, 0.90]], "verdict": "unsure"}
    align = {"align_char": ref, "align_op": "equal"}
    lay = {"char": lay_char, "p": lay_p, "group": group}
    sig = CS.extract_cell_signals(rec, gm_rec=gm, align_rec=align, layered_rec=lay)
    return rec, sig


def _pk(a, b):
    return "V" if {a, b} == {"戸", "戶"} else "C"


def test_layered_group_string_is_split():
    _, sig = _sig()
    assert sig.candidates.ctx.layered_group == ("日", "曰")


def test_override_over_ref_requires_p999():
    _, sig = _sig(ref="日", lay_char="曰", lay_p=0.9993)
    pick = AP.PickResult(char="日", channel="ref_lib", provenance="match")
    o = AP.ctx_override(sig, pick, pair_kind_fn=_pk)
    assert o is not None and o.kind == "over_ref" and o.char == "曰" and o.from_char == "日"
    _, sig2 = _sig(ref="日", lay_char="曰", lay_p=0.995)
    assert AP.ctx_override(sig2, pick, pair_kind_fn=_pk) is None


def test_override_agree_ref_p99():
    _, sig = _sig(lay_p=0.9929)
    pick = AP.PickResult(char="日", channel="ref_lib", provenance="match")
    o = AP.ctx_override(sig, pick, pair_kind_fn=_pk)
    assert o is not None and o.kind == "agree_ref" and o.char == "曰"
    _, sig2 = _sig(lay_p=0.95)
    assert AP.ctx_override(sig2, pick, pair_kind_fn=_pk) is None


def test_override_not_for_variant_pair_or_outside_group_or_human():
    pick = AP.PickResult(char="戸", channel="ref_lib", provenance="match")
    _, sig = _sig(char="戸", ref="戶", lib="戸", lay_char="戶", group="戸戶")
    assert AP.ctx_override(sig, pick, pair_kind_fn=_pk) is None
    pick2 = AP.PickResult(char="日", channel="ref_lib", provenance="match")
    _, sig2 = _sig(group="己已")  # 文意字组里没有这两个字：模型没比较过
    assert AP.ctx_override(sig2, pick2, pair_kind_fn=_pk) is None
    _, sig3 = _sig(ruling=True)
    sig3 = CS.extract_cell_signals(
        AdmitRec(id="01:112:7:11", slot=11, sub="b", admit=True, char="日", channel="human",
                 provenance="human", evidence={"pin_level": "human"}),
        align_rec={"align_char": "曰"}, layered_rec={"char": "曰", "p": 0.9999, "group": "日曰"})
    if sig3.source.ruling_class in ("user", "member"):
        assert AP.ctx_override(sig3, pick2, pair_kind_fn=_pk) is None


def test_ri_yue_pending_cell_admits_with_ctx_override():
    """日曰：机器首选 日（字形库），整理本与文意都是曰，近形拦截不再把它压在待审。"""
    rec, sig = _sig(lay_p=0.9929)
    pick = AP.PickResult(char="日", channel="ref_lib", provenance="match")
    base = AP.decide_admit(sig, mode="engine", pick=pick, current_admit=False)
    assert base.admit is False and base.reason_code == "hold:near_form_risk"
    o = AP.ctx_override(sig, pick, pair_kind_fn=_pk)
    new_pick = AP.PickResult(char=o.char, channel="context", provenance="context")
    res = AP.decide_admit(sig, mode="engine", pick=new_pick, current_admit=False, ctx_ovr=o)
    assert res.admit is True and res.char == "曰"
    assert "near_form_risk" in res.overridden_risks


def test_over_ref_admits_with_reason_ctx_override():
    rec, sig = _sig(ref="日", lay_char="曰", lay_p=0.9996)
    pick = AP.PickResult(char="日", channel="ref_lib", provenance="match")
    o = AP.ctx_override(sig, pick, pair_kind_fn=_pk)
    new_pick = AP.PickResult(char=o.char, channel="context", provenance="context")
    res = AP.decide_admit(sig, mode="engine", pick=new_pick, current_admit=False, ctx_ovr=o)
    assert res.admit is True and res.char == "曰"
    assert res.reason_code == "admit:ctx_override"


def test_hard_veto_still_wins_over_ctx_override():
    rec, sig = _sig(lay_p=0.9999, doubts=("near_form", "ref_simplified"))
    pick = AP.PickResult(char="日", channel="ref_lib", provenance="match")
    o = AP.ctx_override(sig, pick, pair_kind_fn=_pk)
    if o is not None:
        new_pick = AP.PickResult(char=o.char, channel="context", provenance="context")
        res = AP.decide_admit(sig, mode="engine", pick=new_pick, current_admit=False, ctx_ovr=o)
        assert res.admit is False


_MIXED = (frozenset("日曰"), frozenset("己已巳"))


def test_mixed_group_ignores_ref_entirely():
    """混用字不看参校本：整理本空／与文意相反，文意 p≥0.99 都放；p<0.99 即使整理本同意也不放。"""
    pick = AP.PickResult(char="日", channel="ref_lib", provenance="match")
    for ref in ("曰", "日", None):
        rec, sig = _sig(ref=ref or "", lay_p=0.9931)
        if ref is None:
            sig = CS.extract_cell_signals(rec, gm_rec={"candidates": [["日", 0.96], ["曰", 0.9]], "verdict": "unsure"},
                                          layered_rec={"char": "曰", "p": 0.9931, "group": "日曰"})
        o = AP.ctx_override(sig, pick, pair_kind_fn=_pk, mixed_groups=_MIXED)
        assert o is not None and o.kind == "mixed" and o.char == "曰", ref
        new_pick = AP.PickResult(char=o.char, channel="context", provenance="context")
        res = AP.decide_admit(sig, mode="engine", pick=new_pick, current_admit=False, ctx_ovr=o, mixed=True)
        assert res.admit is True and res.char == "曰", ref
    _, sig_lo = _sig(lay_p=0.95)
    assert AP.ctx_override(sig_lo, pick, pair_kind_fn=_pk, mixed_groups=_MIXED) is None
    # 整理本同意、文意 p 不够：混用字里整理本不再算一路独立证据
    pick_yue = AP.PickResult(char="曰", channel="match_ref", provenance="match")
    res = AP.decide_admit(sig_lo, mode="engine", pick=pick_yue, current_admit=False, mixed=True)
    assert res.admit is False


def test_mixed_group_of_needs_group_member_in_cell():
    _, sig = _sig()
    assert AP.mixed_group_of(sig, "日", _MIXED) == frozenset("日曰")
    assert AP.mixed_group_of(sig, "木", _MIXED) is None
    assert AP.mixed_group_of(sig, "日", ()) is None

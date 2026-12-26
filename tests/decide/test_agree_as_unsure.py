# -*- coding: utf-8 -*-
"""3a 一致度升档 same（via=agree:*）第四步按 unsure 用（CV4 2026-12-01）：agree_as_unsure／agree_admit。自造数据。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import page_match
from open_guji_cv.eval.decide_bench import guards_check as G
from open_guji_cv.steps.align_ref import AlignRefParams
from open_guji_cv.steps.context_decide import ContextDecideParams
from open_guji_cv.steps.decide import agree_unsure
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _consensus_fallback
from open_guji_cv.steps.seed_admit_lanes import agree_admit_decide

BOOK, PAGE, COL = "tbook", 1, 1


def _match():
    return page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="same", char="簡", cov=0.995, via="agree:1.00", candidates=[("簡", 0.995)]),
        dict(slot=2, verdict="same", char="爲", cov=0.995, via="consensus:5", candidates=[("爲", 0.995)]),
        dict(slot=3, verdict="same", char="山", cov=0.999, matched_id="g1", candidates=[("山", 0.999)]),
    ])


def test_params_default_and_dump():
    import pytest
    assert "agree_as_unsure" not in SeedAdmitParams.model_fields and SeedAdmitParams().agree_admit is False
    assert "agree_as_unsure" not in SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert SeedAdmitParams(agree_as_unsure=True).model_dump() == SeedAdmitParams().model_dump()
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(agree_as_unsure=False)
    assert "agree_admit" not in SeedAdmitParams().model_dump()
    assert "agree_as_unsure" not in ContextDecideParams(corpus_fingerprint="x").model_dump()
    assert "agree_as_unsure" not in ContextDecideParams.model_fields      # 12-23 退役：恒开，写 false 报错（core/retired_params）
    assert "agree_as_unsure" not in AlignRefParams().model_dump()


def test_fallback_agree_demoted_regardless_of_ref():
    m = _match()
    out = _consensus_fallback(m, {f"{BOOK}:{PAGE}:{COL}:1": ("簡", "equal")}, consensus=False, agree=True)
    got = {r.slot: r for r in out.columns[0].chars}
    assert (got[1].verdict, got[1].char, got[1].via) == ("unsure", None, None)
    assert got[2] is m.columns[0].chars[1] and got[3] is m.columns[0].chars[2]     # consensus=False 不动共识 same


def test_fallback_default_does_not_touch_agree():
    m = _match()
    out = _consensus_fallback(m, {})
    got = {r.slot: r for r in out.columns[0].chars}
    assert got[1].verdict == "same"      # agree=False：agree same 当普通 same


def test_agree_unsure_helper():
    m = _match()
    out = agree_unsure(m)
    got = {r.slot: r for r in out.columns[0].chars}
    assert got[1].verdict == "unsure" and got[2].verdict == "same" and got[3] is m.columns[0].chars[2]
    m2 = page_match(PAGE, BOOK, col=COL, recs=[dict(slot=1, verdict="same", char="山", cov=0.999)])
    assert agree_unsure(m2) is m2 and agree_unsure(None) is None


def test_agree_admit_decide_guards():
    raw = _match().columns[0].chars[0]
    assert agree_admit_decide(raw=raw, doubts=[], ref="簡") == "簡"
    assert agree_admit_decide(raw=raw, doubts=[], ref=None) == "簡"
    assert agree_admit_decide(raw=raw, doubts=[], ref="筒") is None            # 与整理本字不同不放
    assert agree_admit_decide(raw=raw, doubts=[], ref="簡", group_review=True) is None
    assert agree_admit_decide(raw=_match().columns[0].chars[1], doubts=[], ref="爲") is None   # 共识 same 不走本通道


def test_channel_audit_has_agree_row():
    res = [dict(category="wrong_admit_audit", audit_channel="rare_ref", admit=True, ok=True, char="a", human="a")]
    ca = G.channel_audit(res)
    assert ca["agree_admit"]["admit_n"] == 0 and ca["agree_admit"]["open_ok"] is False
    assert G.channel_audit([]) == {}


def test_carrier_fn_consensus_same_not_carrier():
    """align_ref.carrier_fn：共识升档 same（via=consensus:*）不当「库判 same」锚定载体，走候选首位；直判 same 照旧（2026-12-22，GUJI-800）。"""
    from open_guji_cv.steps.align_ref import carrier_fn
    m = page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="same", char="爲", cov=0.995, via="consensus:5", candidates=[("為", 0.995), ("爲", 0.99)]),
        dict(slot=2, verdict="same", char="山", cov=0.999, matched_id="g1", candidates=[("出", 0.999), ("山", 0.99)]),
    ])
    best = carrier_fn(m, None, None)
    assert best(f"{BOOK}:{PAGE}:{COL}:1") == "為"      # 共识 same：按候选首位
    assert best(f"{BOOK}:{PAGE}:{COL}:2") == "山"      # 直判 same：取库字

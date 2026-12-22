# -*- coding: utf-8 -*-
"""差一横字对无参照闸 `_near_pair_noref_pass`（CV4 2026-12-22，CV3 15:31Z：康熙03 43:1:17a 止 走 context 错放）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_lanes import _near_pair_noref_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams

PAIRS = frozenset(frozenset(q) for q in SeedAdmitParams().iron_near_pair_pairs)


def _rec(i, ch, channel="context", prov="context", admit=True):
    return NS(id=i, admit=admit, char=ch, channel=channel if admit else None, provenance=prov if admit else "",
              evidence={"cov": 0.99}, doubts=[])


def _run(recs, amap=None):
    logs: list = []
    return _near_pair_noref_pass(NS(log=logs.append), 3, [NS(chars=recs)], amap or {}, PAIRS), logs


def test_context_admit_without_ref_demoted():
    r = _rec("03:43:1:17a", "止")
    n, logs = _run([r])
    assert n == 1 and logs and (r.admit, r.channel, r.provenance) == (False, None, "")
    assert "iron_near_pair" in r.doubts and r.evidence["iron_near_pair"]["noref"] is True and r.evidence["iron_near_pair"]["partner"] == "正"
    assert r.evidence["demoted_from"] == {"channel": "context", "by": "iron_near_pair"}


def test_with_ref_keeps_even_if_ref_differs():
    r = _rec("a:1:1:1", "止")
    assert _run([r], {r.id: ("正", "replace")})[0] == 0 and r.admit      # 有整理本对位的归 iron_near_pair_gate，不在这里


def test_human_and_other_chars_untouched():
    h = _rec("a:1:1:2", "正", channel="human", prov="human")
    o = _rec("a:1:1:3", "日")
    p = _rec("a:1:1:4", "未", channel="match_solo", prov="match")
    i = _rec("a:1:1:6", "正", channel="iron", prov="iron")      # iron 另有近形对窄闸，不在这里
    pend = _rec("a:1:1:5", "木", admit=False)
    n, _ = _run([h, o, p, pend, i])
    assert n == 1 and h.admit and o.admit and not p.admit and not pend.admit and i.admit


def test_all_pairs():
    recs = [_rec(f"a:1:1:{i}", c) for i, c in enumerate("氏氐木本正止末未")]
    n, _ = _run(recs)
    assert n == 8

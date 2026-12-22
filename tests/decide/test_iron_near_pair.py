# -*- coding: utf-8 -*-
"""铁证近形对近平手闸 `_iron_near_pair_pass`（CV4 2026-12-22，康熙03 正／止、氐／氏、本／木 四格错放）。
候选分数取自康熙03 v0.12.11 包里 glyph_match 的真值（cov 差 0.0002–0.0047）；整理本为空（康熙03 无参校本）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_lanes import _iron_near_pair_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams

PAIRS = frozenset(frozenset(q) for q in SeedAdmitParams().iron_near_pair_pairs)
GAP = SeedAdmitParams().iron_near_pair_gap


def _rec(i, ch, channel="iron", prov="iron", admit=True):
    return NS(id=i, admit=admit, char=ch, channel=channel if admit else None, provenance=prov if admit else "",
              evidence={"cov": 0.99}, doubts=[])


def _m(*cands):
    return NS(candidates=[list(c) for c in cands])


def _run(recs, mm, amap=None, gap=GAP, pairs=PAIRS, dmap=None):
    logs: list = []
    n = _iron_near_pair_pass(NS(log=logs.append), 3, [NS(chars=recs)], mm, amap or {}, pairs, gap, dmap)
    return n, logs


# 康熙03 四格（放行字 / 伴字 / cov 差）：43:1:17a 正/止 .0002、37:2:19a 正/止 .0010、39:5:9a 氐/氏 .0039、51:2:6b 本/木 .0047
KX03 = [("03:43:1:17a", "正", "止", 0.9975, 0.9973), ("03:37:2:19a", "正", "止", 0.9984, 0.9974),
        ("03:39:5:9a", "氐", "氏", 0.9963, 0.9924), ("03:51:2:6b", "本", "木", 0.9973, 0.9926)]


def test_kx03_four_cells_demoted():
    recs = [_rec(i, a) for i, a, b, ca, cb in KX03]
    mm = {i: _m((a, ca), (b, cb), ("其", 0.5)) for i, a, b, ca, cb in KX03}
    n, logs = _run(recs, mm)
    assert n == 4 and logs
    for r, (i, a, b, ca, cb) in zip(recs, KX03):
        assert (r.admit, r.channel, r.provenance) == (False, None, "")
        assert "iron_near_pair" in r.doubts
        assert r.evidence["iron_near_pair"]["partner"] == b and r.evidence["iron_near_pair"]["ref"] is None
        assert r.evidence["demoted_from"] == {"channel": "iron", "by": "iron_near_pair"}


def test_ref_agrees_with_admit_keeps():
    r = _rec("v:1:1:1", "正")
    n, _ = _run([r], {r.id: _m(("正", 0.999), ("止", 0.998))}, {r.id: ("正", "equal")})
    assert n == 0 and r.admit


def test_ref_other_char_demotes():
    r = _rec("v:1:1:1", "木")
    n, _ = _run([r], {r.id: _m(("木", 0.999), ("本", 0.998))}, {r.id: ("本", "replace")})
    assert n == 1 and not r.admit and r.evidence["iron_near_pair"]["ref"] == "本"


def test_gap_at_or_above_threshold_keeps():
    r = _rec("v:1:1:1", "正")
    n, _ = _run([r], {r.id: _m(("正", 0.9990), ("止", 0.9940))})
    assert n == 0 and r.admit


def test_partner_higher_than_admit_demotes():
    r = _rec("v:1:1:1", "木")
    n, _ = _run([r], {r.id: _m(("本", 0.9980), ("木", 0.9970))})
    assert n == 1 and r.evidence["iron_near_pair"]["gap"] < 0


def test_pairs_not_listed_not_touched():
    for a, b in ("大太", "千干", "日曰", "己已", "予子"):
        r = _rec("v:1:1:1", a)
        n, _ = _run([r], {r.id: _m((a, 0.999), (b, 0.9985))})
        assert n == 0 and r.admit, (a, b)


def test_only_iron_machine_admits():
    human = _rec("v:1:1:1", "正", channel="human", prov="human")
    ref = _rec("v:1:1:2", "正", channel="match_ref", prov="match_ref")
    off = _rec("v:1:1:3", "正", admit=False)
    mm = {x.id: _m(("正", 0.999), ("止", 0.9989)) for x in (human, ref, off)}
    n, _ = _run([human, ref, off], mm)
    assert n == 0 and human.admit and ref.admit and "iron_near_pair" not in off.doubts


def test_no_candidates_or_missing_record_is_skipped():
    a, b = _rec("v:1:1:1", "正"), _rec("v:1:1:2", "正")
    n, _ = _run([a, b], {a.id: _m()})
    assert n == 0 and a.admit and b.admit


def test_default_not_in_params_dump_and_off_switch():
    keys = ("iron_near_pair_gate", "iron_near_pair_gap", "iron_near_pair_pairs", "iron_near_pair_ctx_margin")
    d = SeedAdmitParams().model_dump()
    assert not any(k in d for k in keys)                      # 缺省不进 dump，旧册参数指纹不因这三个键变
    off = SeedAdmitParams(iron_near_pair_gate=False).model_dump()
    assert off.get("iron_near_pair_gate") is False
    assert "iron_near_pair_gate" in off


def test_reason_is_near_form_guard():
    from open_guji_cv.steps.char_decide_reasons import _near_form
    c = NS(evidence={}, codes={"iron_near_pair"}, has_ref=False)
    assert _near_form(c, NS(near_pairs=set())) is True


def test_context_on_admit_side_puts_back():
    r = _rec("v:1:1:1", "正")
    mm = {r.id: _m(("正", 0.9990), ("止", 0.9985))}
    agree = NS(ranked=[["正", 0.5], ["止", 0.3]], margin=0.2, source="context")
    db_same = NS(ranked=[["正", 1.0]], margin=1.0, source="db_same")   # 康熙03 氐／本：库判同，不是文意
    weak = NS(ranked=[["正", 0.5], ["止", 0.49]], margin=0.01, source="context")
    other = NS(ranked=[["止", 0.5], ["正", 0.3]], margin=0.2, source="context")
    n, _ = _run([r], mm, dmap={r.id: agree})
    assert n == 0 and r.admit                                  # 文意站放行字这边：放回
    for d in (weak, other, db_same):
        r = _rec("v:1:1:1", "正")
        n, _ = _run([r], mm, dmap={r.id: d})
        assert n == 1 and not r.admit, d


def test_group_ctx_solver_agree_puts_back():
    """殿本64:133:2:8b「家藏本」：木本字组 ctx 强证据解 pick=本、decision=keep → 放回不拦（cov 伴字木更高 −0.0025）。"""
    r = _rec("64:133:2:8b", "本")
    r.evidence["group"] = {"decision": "keep", "pick": "本", "id": "mb",
                           "solvers": [{"solver": "ctx", "char": "本", "strong": True, "why": "agree"}]}
    n, _ = _run([r], {r.id: _m(("本", 0.9989), ("木", 0.9990))})
    assert n == 0 and r.admit
    # 字组解没有强证据／pick 不是放行字 → 照拦
    for g in ({"decision": "keep", "pick": "本", "solvers": [{"solver": "ctx", "char": "本", "strong": False, "why": "agree"}]},
              {"decision": "keep", "pick": None, "solvers": [{"solver": "ctx", "char": None, "why": "abstain:ctx_l1"}]},
              {"decision": "keep", "pick": "木", "solvers": [{"solver": "ctx", "char": "木", "strong": True, "why": "agree"}]}):
        r2 = _rec("v:1:1:2", "本")
        r2.evidence["group"] = g
        n, _ = _run([r2], {r2.id: _m(("本", 0.9989), ("木", 0.9990))})
        assert n == 1 and not r2.admit

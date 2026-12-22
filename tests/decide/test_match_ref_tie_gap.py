# -*- coding: utf-8 -*-
"""库平分让整理本（CV3 2026-12-16，三国志 06 王／主、大／太）：seed_admit.match_ref_tie_gap、align_ref.lib_gate_near 并认形近字组登记表。自造数据。"""
from __future__ import annotations

from helpers import page_match
from open_guji_cv.steps.seed_admit import SeedAdmitParams
from open_guji_cv.steps.seed_admit_pick import tie_to_ref
from open_guji_cv.steps.align_ref import _same_group_near

BOOK, PAGE, COL = "tbook", 1, 1


def _key(slot):
    return f"{BOOK}:{PAGE}:{COL}:{slot}"


def _m():
    return page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="unsure", cov=0.9985, guard="conflict", candidates=[("主", 0.9985), ("王", 0.9981), ("玉", 0.98)]),
        dict(slot=2, verdict="unsure", cov=0.9985, guard="conflict", candidates=[("主", 0.9985), ("王", 0.9900)]),     # 差 0.0085 > gap
        dict(slot=3, verdict="unsure", cov=0.998, candidates=[("山", 0.998), ("王", 0.9975)]),                          # 山／王 不同组
        dict(slot=4, verdict="same", char="主", cov=0.999, matched_id="g1", candidates=[("主", 0.999), ("王", 0.9987)]),
        dict(slot=5, verdict="unsure", cov=0.9985, candidates=[("王", 0.9985), ("主", 0.9981)]),                         # 首位已是整理本字
    ])


def test_default_off_and_hidden():
    assert SeedAdmitParams().match_ref_tie_gap == 0.0
    assert "match_ref_tie_gap" not in SeedAdmitParams().model_dump(mode="json", context={"hash": True})


def test_tie_to_ref_moves_ref_first():
    m = _m()
    refs = {_key(i): ("王", "equal") for i in range(1, 6)}
    out, n = tie_to_ref(m, refs, 0.003)
    got = {r.slot: r for r in out.columns[0].chars}
    assert n == 2
    assert got[1].candidates[0][0] == "王" and got[1].guard is None and got[1].verdict == "unsure" and got[1].via == "tie_ref:主"
    assert got[1].cov == 0.9981 and [c for c, _ in got[1].candidates] == ["王", "主", "玉"]
    assert got[4].candidates[0][0] == "王" and got[4].verdict == "unsure" and got[4].char is None     # 判了 same 的主也退成 unsure，让整理本定
    for s in (2, 3, 5):
        assert got[s] is m.columns[0].chars[s - 1]           # 差太大／不同组／本来就首位：对象原样


def test_tie_to_ref_no_ref_no_change():
    m = _m()
    out, n = tie_to_ref(m, {}, 0.003)
    assert n == 0 and out is m


def test_same_group_near_includes_pair_registry():
    assert _same_group_near("王", "主") and _same_group_near("大", "太")
    assert not _same_group_near("山", "王")


def test_tie_to_ref_excludes_wenyi_group_pairs():
    """文意组（千干、日曰…）不凭整理本让位（CV3 12-22 文意判 16:107:2:9 千→干 放错）。"""
    m = page_match(PAGE, BOOK, col=COL, recs=[
        dict(slot=1, verdict="unsure", cov=0.9985, candidates=[("千", 0.9985), ("干", 0.9982)]),
        dict(slot=2, verdict="unsure", cov=0.9985, candidates=[("日", 0.9985), ("曰", 0.9982)]),
    ])
    out, n = tie_to_ref(m, {_key(1): ("干", "equal"), _key(2): ("曰", "equal")}, 0.003)
    assert n == 0 and out is m

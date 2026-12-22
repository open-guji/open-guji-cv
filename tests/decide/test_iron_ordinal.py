# -*- coding: utf-8 -*-
"""序数位闸 `_iron_ordinal_pass`（CV4 2026-12-22；v0.12.15 只摘 dev 66e01aa0d＋161aefa18 的序数位部分）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_lanes import _iron_ordinal_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _rec(i, ch, channel="iron", prov="iron", admit=True, sub=None):
    return NS(id=i, admit=admit, char=ch, channel=channel if admit else None, provenance=prov if admit else "",
              evidence={}, doubts=[], sub=sub)


def _run(cols):
    logs: list = []
    n = _iron_ordinal_pass(NS(log=logs.append), 12, [NS(chars=c) for c in cols])
    return n, logs


def test_default_on():
    assert SeedAdmitParams().iron_ordinal_hold is True


def test_di_gan_demoted():
    col = [_rec("a", "第", channel="ref"), _rec("b", "干"), _rec("c", "二", channel="ref")]
    n, logs = _run([col])
    assert n == 1 and logs
    r = col[1]
    assert (r.admit, r.channel, r.provenance) == (False, None, "")
    assert "iron_near_pair" in r.doubts and r.evidence["iron_near_pair"] == {"partner": "第", "ordinal": True}
    assert r.evidence["demoted_from"] == {"channel": "iron", "by": "iron_near_pair"}


def test_juan_qian_demoted_but_digit_qian_kept():
    c1 = [_rec("a", "卷"), _rec("b", "千")]
    c2 = [_rec("c", "三"), _rec("d", "千")]
    n, _ = _run([c1, c2])
    assert n == 1 and not c1[1].admit and c2[1].admit


def test_digit_neighbours_gan():
    c1 = [_rec("a", "二"), _rec("b", "干")]
    c2 = [_rec("c", "干"), _rec("d", "五")]
    c3 = [_rec("e", "若"), _rec("f", "干"), _rec("g", "人")]
    n, _ = _run([c1, c2, c3])
    assert n == 2 and not c1[1].admit and not c2[0].admit and c3[1].admit


def test_skip_human_non_iron_and_sub():
    c = [_rec("a", "第"), _rec("b", "干", prov="human"), _rec("c", "第"), _rec("d", "干", channel="ref"),
         _rec("e", "第"), _rec("f", "干", sub="a")]
    n, _ = _run([c])
    assert n == 0 and all(r.admit for r in c)


def test_prev_skips_jiazhu():
    c = [_rec("a", "第"), _rec("x", "注", sub="a"), _rec("b", "干")]
    n, _ = _run([c])
    assert n == 1 and not c[2].admit

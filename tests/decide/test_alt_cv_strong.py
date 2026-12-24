"""备选选列的墨高变异门槛（CV4 2026-12-24，脉经 5:34:9）：备选整列明显更好时放宽到 1.5 倍。

人钉框的备选格表开了 `cell_shrink.manual_ink_fit` 后框贴墨、各格框高差变大，墨高变异比旧框高；5:34:9 备选 0.154 对主切 0.114×1.2，
被否，整列退回主切法（并格、读字错位）。门槛只在两种切法读字差不多时有用：备选待审少 ≥2、背书与冲突都不输、对上整理本的字不少，就放宽。
没有新参数，其余列的结论不变。
"""

from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.steps import seed_admit_altcut as ac


def _run(monkeypatch, *, rm, ra, bm, ba, km, ka, cv_m, cv_a, eq_m=10, eq_a=10):
    stats = {"m": (rm, bm, km), "a": (ra, ba, ka)}
    monkeypatch.setattr(ac, "_col_stats", lambda adm, col, ref: stats[adm])
    monkeypatch.setattr(ac, "_ink_cv", lambda chars, col: ((cv_m if chars == "cm" else cv_a), 20))
    monkeypatch.setattr(ac, "_first_cell_tall", lambda chars, col: False)
    monkeypatch.setattr(ac, "_unmatched", lambda adm, col, ref: 0)
    monkeypatch.setattr(ac, "_eq_count", lambda ref, col: eq_m if ref == "rm" else eq_a)
    trace: list = []
    out = ac._pick_alt_cols_inner([9], "m", "a", "rm", "ra", "cm", "ca", False, 0, False, None, trace)
    return out, [t[1] for t in trace]


def test_strong_alt_passes_relaxed_cv(monkeypatch):
    # 5:34:9：主切待审 4、备选 0，墨高变异 0.154 对 0.114（1.35 倍）：换
    out, why = _run(monkeypatch, rm=4, ra=0, bm=17, ba=22, km=0, ka=0, cv_m=0.114, cv_a=0.154)
    assert out == [9] and why == ["pick"]


def test_cv_above_relaxed_limit_still_rejected(monkeypatch):
    out, why = _run(monkeypatch, rm=4, ra=0, bm=17, ba=22, km=0, ka=0, cv_m=0.114, cv_a=0.20)
    assert out == [] and why == ["ink_cv"]


def test_small_gain_keeps_old_cv_limit(monkeypatch):
    # 待审只少 1 格（走 by_backed 之类的路）时不放宽：1.35 倍仍否
    out, why = _run(monkeypatch, rm=2, ra=1, bm=10, ba=14, km=0, ka=0, cv_m=0.114, cv_a=0.154)
    assert out == [] and why[-1] in ("ink_cv", "gain")


def test_not_strong_when_backing_conflict_or_eq_worse(monkeypatch):
    for kw in ({"ba": 16}, {"ka": 1, "km": 0}, {"eq_a": 5}):
        base = dict(rm=4, ra=0, bm=17, ba=22, km=0, ka=0, cv_m=0.114, cv_a=0.154)
        base.update(kw)
        out, why = _run(monkeypatch, **base)
        assert out == [] and why[-1] in ("ink_cv", "gain"), kw


def test_within_old_limit_unchanged(monkeypatch):
    out, why = _run(monkeypatch, rm=4, ra=0, bm=17, ba=22, km=0, ka=0, cv_m=0.114, cv_a=0.130)
    assert out == [9] and why == ["pick"]

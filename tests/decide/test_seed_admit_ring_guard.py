# -*- coding: utf-8 -*-
"""圈形守卫 `_ring_guard_pass`（恒开）：图判为圈的已放行非符号字格不当字放行（汉书圆圈被放成「宋」）；数据自造。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps import seed_admit_cell_state as scs

B = "tbook:1"


def _ring(n=60, r=22, t=4, gap=0):
    yy, xx = np.mgrid[:n, :n]
    d = np.hypot(yy - n / 2, xx - n / 2)
    ink = (d >= r - t / 2) & (d <= r + t / 2)
    if gap:
        ang = np.degrees(np.arctan2(yy - n / 2, xx - n / 2))
        ink &= ~(np.abs(ang) < gap / 2)
    return ink


def _gray(ink):
    return np.where(ink, 0, 255).astype(np.uint8)


def _cross(n=60):                       # 十字：中心有墨，不是圈
    a = np.zeros((n, n), bool)
    a[8:52, 28:32] = True
    a[28:32, 8:52] = True
    return a


def _run(cells, ref, imgs, monkeypatch, mm=None):
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=c.get("admit", True), char=c.get("char"),
                     doubts=list(c.get("doubts", [])), channel=c.get("channel", "match_ref"),
                     provenance=c.get("provenance", "match"), evidence=c.get("evidence") or {})
            for s, c in cells.items()]
    monkeypatch.setattr("open_guji_cv.steps.seed_admit_common._page_patch",
                        lambda ctx, page, col, slot, sub: imgs[slot])
    amap = {f"{B}:1:{s}": (c, "equal") for s, c in ref.items()}
    mmap = {f"{B}:1:{s}": NS(char=c) for s, c in (mm or {}).items()}
    out = scs._ring_guard_pass(NS(), 1, NS(patch_missing="raise"), [ColumnAdmit(col=1, chars=recs)], amap, {}, mmap, {})
    return out, {r.slot: r for r in recs}


def test_ref_empty_or_symbol_becomes_circle(monkeypatch):
    (n_new, n_back), r = _run({1: {"char": "宋"}, 2: {"char": "宋"}}, {1: "○"}, {1: _gray(_ring()), 2: _gray(_ring(gap=60))},
                              monkeypatch)
    assert (n_new, n_back) == (0, 0)
    for s, via in ((1, "ref_symbol"), (2, "ref_empty")):
        assert (r[s].admit, r[s].channel, r[s].char, r[s].provenance) == (True, "symbol_shape", "○", "match")
        assert r[s].evidence["ring_guard"]["via"] == via and r[s].evidence["ring_guard"]["prev"] == "宋"
        assert r[s].evidence["demoted_from"]["by"] == "ring_guard"


def test_ref_shift_to_next_cell_becomes_circle(monkeypatch):
    # 参校字「宋」落在圆圈格，下一格库首位就是宋（参校错开一格）→ 改放 ○
    (_, n_back), r = _run({1: {"char": "宋"}, 2: {"admit": False, "char": None}}, {1: "宋"},
                          {1: _gray(_ring()), 2: _gray(_cross())}, monkeypatch, mm={2: "宋"})
    assert n_back == 0 and r[1].char == "○" and r[1].evidence["ring_guard"]["via"] == "ref_shift"


def test_ref_char_not_shifted_goes_back_to_review(monkeypatch):
    (_, n_back), r = _run({1: {"char": "宋"}, 2: {"admit": False}}, {1: "宋"},
                          {1: _gray(_ring()), 2: _gray(_cross())}, monkeypatch, mm={2: "不"})
    assert n_back == 1 and r[1].admit is False and r[1].channel is None and "symbol" in r[1].doubts
    assert r[1].evidence["ring_guard"]["via"] == "hold" and r[1].char == "宋"


def test_keep_list_human_nonring_and_nonadmitted_untouched(monkeypatch):
    (n_new, n_back), r = _run(
        {1: {"char": "曰"}, 2: {"char": "口"}, 3: {"char": "宋", "provenance": "human", "channel": "human", "evidence": {"pin_level": "human"}},
         4: {"char": "二"}, 5: {"admit": False, "char": None}, 6: {"char": "宋", "doubts": ["occluded"]}},
        {s: "宋" for s in range(1, 7)},
        {1: _gray(_ring()), 2: _gray(_ring()), 3: _gray(_ring()), 4: _gray(_cross()), 5: _gray(_ring()), 6: _gray(_ring())},
        monkeypatch)
    assert (n_new, n_back) == (0, 0)
    assert [r[s].char for s in (1, 2, 3, 4, 6)] == ["曰", "口", "宋", "二", "宋"] and r[5].admit is False
    assert all("ring_guard" not in (r[s].evidence or {}) for s in range(1, 7))


def test_ref_is_keep_char_untouched(monkeypatch):
    _, r = _run({1: {"char": "宋"}}, {1: "日"}, {1: _gray(_ring())}, monkeypatch)
    assert r[1].char == "宋" and r[1].admit

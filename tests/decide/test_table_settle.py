"""table_order 的 reads：3a 的候选和小字形库的候选合起来定字（`impl/table/settle`）。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.impl.table import read_order as ro
from open_guji_cv.impl.table import settle as st
from open_guji_cv.products.kinds.table_order import OrderRead, PageTableOrder


def _pairs(text: str) -> ro.Pairs:
    chars = sorted({ro.norm(c) for c in text} | {ro.BOS, ro.EOS, *"一丁七丈"})
    ix, n, bi = {c: i for i, c in enumerate(chars)}, len(chars), {}
    k = [ix[ro.BOS], *(ix[ro.norm(c)] for c in text)]
    for a, b in zip(k, k[1:]):
        bi[a * n + b] = 90
    key = np.array(sorted(bi), np.int64)
    none = np.array([], np.int64), np.array([], np.int64)
    return ro.Pairs("".join(chars), np.full(n, 100), (key, np.array([bi[q] for q in key])), none)


def test_close_call_is_settled_by_the_other_bank():
    """3a 上「候」只高一点点，小字形库明明白白是「侯」。"""
    m = st.merge([("候", 0.965), ("侯", 0.959)], [("侯", 0.93), ("候", 0.7)])
    assert max(m, key=m.get) == ro.norm("侯")


def test_char_known_to_one_side_only_pays_a_little():
    m = st.merge([("甲", 0.9), ("申", 0.8)], [("由", 0.6)])
    assert m[ro.norm("申")] == 0.8 + st.BANK * (0.6 - st.MISS)
    assert m[ro.norm("由")] == 0.8 - st.MISS + st.BANK * 0.6


def test_words_break_a_tie_but_not_a_clear_reading():
    p = _pairs("元年")
    y, z = ro.norm("年"), ro.norm("罕")
    first = {ro.norm("元"): 2.0}
    assert st.settle([first, {z: 2.0, y: 1.99}], p)[1] == y
    assert st.settle([first, {z: 3.5, y: 1.99}], p)[1] == z


def test_char_both_banks_are_sure_of_is_not_changed_by_context():
    """书影上清清楚楚写错的字，照写。"""
    p = _pairs("元年")
    y, z = ro.norm("年"), ro.norm("罕")
    a, b = [("罕", 0.95), ("年", 0.9)], [("罕", 0.9), ("年", 0.75)]
    m = st.merge(a, b)
    assert st.agreed(a, b) == z and st.agreed(a, [("年", 0.9)]) == ""
    assert st.settle([{ro.norm("元"): 2.0}, st.firm(m, z)], p)[1] == z
    assert st.settle([{ro.norm("元"): 2.0}, m], p)[1] == y


def test_blank_place_keeps_the_count():
    p = _pairs("元年")
    a, y = ro.norm("元"), ro.norm("年")
    assert st.settle([{a: 1.0}, {}, {y: 1.0}], p) == [a, "", y]
    assert st.settle([], p) == []


def test_form_prefers_the_first_bank():
    c = ro.norm("隱")
    assert st.form(c, [("隠", 0.9)], [("隱", 0.95)]) == "隠"
    assert st.form(c, [], [("隱", 0.95)]) == "隱"


def test_reads_are_left_out_when_empty():
    assert "reads" not in PageTableOrder(page=1).model_dump()
    assert PageTableOrder(page=1, reads=[OrderRead(id="a", char="元", gap=0.4)]).model_dump()["reads"][0]["char"] == "元"

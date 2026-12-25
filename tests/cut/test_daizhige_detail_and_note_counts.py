# -*- coding: utf-8 -*-
"""Unit tests for `daizhige.column_layout_detail` and `jiazhu_split.fit_note_counts`."""
from __future__ import annotations

import numpy as np

from open_guji_cv.impl.keben.jiazhu_split import fit_note_counts
from open_guji_cv.utils.daizhige import (
    LAYOUT_FIELDS,
    column_layout,
    column_layout_detail,
)


# ── column_layout_detail ────────────────────────────────────────────────────

def _assert_base_invariant(col: dict, detail: dict) -> None:
    base = column_layout(col)
    assert base is not None
    assert set(base.keys()) == set(LAYOUT_FIELDS)
    for k in LAYOUT_FIELDS:
        assert detail[k] == base[k]


def test_detail_empty_and_zero_length_return_none():
    assert column_layout_detail({"no": 0, "runs": []}) is None
    assert column_layout_detail({
        "no": 0,
        "runs": [
            {"t": "text", "start": 0, "s": ""},
            {"t": "note", "start": 1, "r": [[0, ""]], "l": [[0, ""]]},
        ],
    }) is None
    assert column_layout({"no": 0, "runs": []}) is None


def test_detail_asymmetric_dianzben_shape():
    """Real vol05 p37 c6 shape: right skips slot 8, left fills slots 5..10."""
    col = {
        "no": 5,
        "runs": [
            {"t": "text", "start": 0, "s": "易林疑說"},
            {"t": "note", "start": 4, "r": [[0, "無卷數"], [4, "浙江"]], "l": [[0, "汪啟淑家藏本"]]},
        ],
    }
    d = column_layout_detail(col)
    assert d is not None
    _assert_base_invariant(col, d)
    assert d["slots"] == list(range(1, 11))
    assert d["notes"] == [5, 6, 7, 9, 10]
    assert d["half"] == [8]
    assert d["half_a"] == []
    assert d["half_b"] == [8]
    assert d["raised"] == 0
    assert d["n_char"] == 4
    assert d["n_a"] == 5
    assert d["n_b"] == 6
    assert d["runs_spec"] == [
        {"t": "text", "start": 1, "end": 4, "n": 4},
        {
            "t": "note",
            "start": 5,
            "end": 10,
            "n_a": 5,
            "n_b": 6,
            "a_slots": [5, 6, 7, 9, 10],
            "b_slots": [5, 6, 7, 8, 9, 10],
            "dense": False,
        },
    ]


def test_detail_raised_slots_text_and_note():
    col = {
        "no": 0,
        "runs": [
            {"t": "text", "start": -1, "s": "上諭朕"},
            {"t": "note", "start": -2, "r": [[0, "甲乙"]], "l": [[0, "丙丁戊"]]},
        ],
    }
    d = column_layout_detail(col)
    assert d is not None
    _assert_base_invariant(col, d)
    assert d["raised"] == 2
    assert d["half_a"] == []
    assert d["half_b"] == [1]
    assert d["notes"] == [-2, -1]
    assert d["n_char"] == 3
    assert d["n_a"] == 2
    assert d["n_b"] == 3
    assert d["runs_spec"] == [
        {"t": "text", "start": -1, "end": 2, "n": 3},
        {
            "t": "note",
            "start": -2,
            "end": 1,
            "n_a": 2,
            "n_b": 3,
            "a_slots": [-2, -1],
            "b_slots": [-2, -1, 1],
            "dense": False,
        },
    ]


def test_detail_left_only_and_right_only_single_line_notes():
    col_left = {"no": 1, "runs": [{"t": "note", "start": 0, "r": [], "l": [[0, "abc"]]}]}
    dl = column_layout_detail(col_left)
    assert dl is not None
    _assert_base_invariant(col_left, dl)
    assert dl["half_a"] == []
    assert dl["half_b"] == [1, 2, 3]
    assert dl["half"] == [1, 2, 3]
    assert dl["notes"] == []
    assert dl["n_char"] == 0
    assert dl["n_a"] == 0
    assert dl["n_b"] == 3
    assert dl["runs_spec"] == [{
        "t": "note",
        "start": 1,
        "end": 3,
        "n_a": 0,
        "n_b": 3,
        "a_slots": [],
        "b_slots": [1, 2, 3],
        "dense": False,
    }]

    col_right = {"no": 2, "runs": [{"t": "note", "start": 2, "r": [[0, "甲乙"]], "l": []}]}
    dr = column_layout_detail(col_right)
    assert dr is not None
    _assert_base_invariant(col_right, dr)
    assert dr["half_a"] == [3, 4]
    assert dr["half_b"] == []
    assert dr["n_a"] == 2
    assert dr["n_b"] == 0


def test_detail_multi_segment_offsets_and_skip_zero_length():
    col = {
        "no": 3,
        "runs": [
            {"t": "text", "start": 0, "s": ""},
            {"t": "text", "start": 0, "s": "正"},
            {"t": "note", "start": 1, "r": [[0, ""]], "l": []},
            {
                "t": "note",
                "start": 1,
                "r": [[0, "甲"], [1, ""], [3, "乙丙"]],
                "l": [[0, "丁戊"], [4, "己"]],
            },
        ],
    }
    d = column_layout_detail(col)
    assert d is not None
    _assert_base_invariant(col, d)
    assert d["half_a"] == [5]
    assert d["half_b"] == [3]
    assert d["notes"] == [2, 6]
    assert d["n_char"] == 1
    assert d["n_a"] == 3
    assert d["n_b"] == 3
    assert d["runs_spec"] == [
        {"t": "text", "start": 1, "end": 1, "n": 1},
        {
            "t": "note",
            "start": 2,
            "end": 6,
            "n_a": 3,
            "n_b": 3,
            "a_slots": [2, 5, 6],
            "b_slots": [2, 3, 6],
            "dense": False,
        },
    ]


def test_detail_dense_multi_char_per_slot():
    col_r = {
        "no": 0,
        "runs": [{
            "t": "note",
            "start": 0,
            "r": [[0, "甲乙"], [0, "丙"]],
            "l": [[0, "丁戊"]],
        }],
    }
    dr = column_layout_detail(col_r)
    assert dr is not None
    _assert_base_invariant(col_r, dr)
    assert dr["n_a"] == 3
    assert dr["n_b"] == 2
    assert dr["runs_spec"][0]["a_slots"] == [1, 2]
    assert dr["runs_spec"][0]["b_slots"] == [1, 2]
    assert dr["runs_spec"][0]["dense"] is True

    col_l = {
        "no": 0,
        "runs": [{
            "t": "note",
            "start": 0,
            "r": [[0, "甲乙"]],
            "l": [[0, "丙丁"], [1, "戊"]],
        }],
    }
    dl = column_layout_detail(col_l)
    assert dl is not None
    _assert_base_invariant(col_l, dl)
    assert dl["n_a"] == 2
    assert dl["n_b"] == 3
    assert dl["runs_spec"][0]["dense"] is True


def test_detail_asymmetric_trailing_both_sides():
    col = {
        "no": 0,
        "runs": [{
            "t": "note",
            "start": 0,
            "r": [[0, "一二三四"]],
            "l": [[0, "甲乙"]],
        }],
    }
    d = column_layout_detail(col)
    assert d is not None
    _assert_base_invariant(col, d)
    assert d["notes"] == [1, 2]
    assert d["half_a"] == [3, 4]
    assert d["half_b"] == []
    assert d["half"] == [3, 4]
    assert d["n_a"] == 4
    assert d["n_b"] == 2
    assert d["runs_spec"][0]["dense"] is False


# ── fit_note_counts ─────────────────────────────────────────────────────────

def _make_banded_ink(
    height: int,
    width: int,
    bands: list[tuple[int, int]],
) -> np.ndarray:
    ink = np.zeros((height, width), dtype=bool)
    for y0, y1 in bands:
        ink[y0:y1, 2:width - 2] = True
    return ink


def _even_bands(top: int, bot: int, k: int, gap: int = 6) -> list[tuple[int, int]]:
    L = bot - top
    cell = L / k
    bands = []
    for i in range(k):
        y0 = int(round(top + i * cell)) + gap // 2
        y1 = int(round(top + (i + 1) * cell)) - gap // 2
        assert y1 > y0
        bands.append((y0, y1))
    return bands


def _assert_cuts_in_gaps(
    cuts: list[float],
    ink: np.ndarray,
    top: int,
    bot: int,
    k: int,
) -> None:
    assert len(cuts) == k + 1
    assert cuts[0] == float(top)
    assert cuts[-1] == float(bot)
    assert all(cuts[i] < cuts[i + 1] for i in range(k))
    for y in cuts[1:-1]:
        assert not ink[int(round(y)), :].any(), f"cut {y} hit ink"


def test_fit_note_counts_equal_4_4():
    top, bot, w = 20, 180, 24
    ink_a = _make_banded_ink(200, w, _even_bands(top, bot, 4, gap=8))
    ink_b = _make_banded_ink(200, w, _even_bands(top, bot, 4, gap=8))
    res = fit_note_counts({"a": ink_a, "b": ink_b}, top, bot, 4, 4)
    assert res is not None
    assert set(res.keys()) == {"a", "b"}
    _assert_cuts_in_gaps(res["a"], ink_a, top, bot, 4)
    _assert_cuts_in_gaps(res["b"], ink_b, top, bot, 4)


def test_fit_note_counts_asymmetric_4_3():
    top, bot, w = 10, 170, 20
    ink_a = _make_banded_ink(190, w, _even_bands(top, bot, 4, gap=8))
    ink_b = _make_banded_ink(190, w, _even_bands(top, bot, 3, gap=10))
    res = fit_note_counts({"a": ink_a, "b": ink_b}, top, bot, 4, 3)
    assert res is not None
    assert set(res.keys()) == {"a", "b"}
    _assert_cuts_in_gaps(res["a"], ink_a, top, bot, 4)
    _assert_cuts_in_gaps(res["b"], ink_b, top, bot, 3)


def test_fit_note_counts_single_side_skips_zero_count_even_with_ink():
    top, bot, w = 0, 120, 20
    ink_a = _make_banded_ink(120, w, _even_bands(top, bot, 3, gap=8))
    ink_b = _make_banded_ink(120, w, _even_bands(top, bot, 3, gap=8))

    res_a = fit_note_counts({"a": ink_a, "b": ink_b}, top, bot, 3, 0)
    assert res_a is not None
    assert list(res_a.keys()) == ["a"]
    _assert_cuts_in_gaps(res_a["a"], ink_a, top, bot, 3)

    res_b = fit_note_counts({"a": ink_a, "b": ink_b}, top, bot, 0, 3)
    assert res_b is not None
    assert list(res_b.keys()) == ["b"]
    _assert_cuts_in_gaps(res_b["b"], ink_b, top, bot, 3)


def test_fit_note_counts_dense_6_6():
    top, bot, w = 0, 72, 16  # 12 px per char, tightly packed
    ink_a = _make_banded_ink(72, w, _even_bands(top, bot, 6, gap=2))
    ink_b = _make_banded_ink(72, w, _even_bands(top, bot, 6, gap=2))
    res = fit_note_counts({"a": ink_a, "b": ink_b}, top, bot, 6, 6)
    assert res is not None
    assert set(res.keys()) == {"a", "b"}
    _assert_cuts_in_gaps(res["a"], ink_a, top, bot, 6)
    _assert_cuts_in_gaps(res["b"], ink_b, top, bot, 6)


def test_fit_note_counts_k_equals_1():
    top, bot, w = 15, 65, 20
    ink_a = _make_banded_ink(80, w, [(25, 55)])
    ink_b = _make_banded_ink(80, w, _even_bands(top, bot, 2, gap=6))

    res = fit_note_counts({"a": ink_a, "b": ink_b}, top, bot, 1, 2)
    assert res is not None
    assert res["a"] == [float(top), float(bot)]
    _assert_cuts_in_gaps(res["b"], ink_b, top, bot, 2)

    res_solo = fit_note_counts({"a": ink_a}, top, bot, 1, 0)
    assert res_solo == {"a": [float(top), float(bot)]}


def test_fit_note_counts_invalid_and_degenerate_return_none():
    ink = _make_banded_ink(60, 12, _even_bands(10, 50, 2, gap=6))
    blank = np.zeros((60, 12), dtype=bool)
    zero_w = np.zeros((60, 0), dtype=bool)

    assert fit_note_counts({"a": ink, "b": ink}, 30, 30, 2, 2) is None
    assert fit_note_counts({"a": ink, "b": ink}, 40, 20, 2, 2) is None
    assert fit_note_counts({"a": ink, "b": ink}, -5, 20, 1, 1) is None
    assert fit_note_counts({"a": ink, "b": ink}, 10, 50, 0, 0) is None
    assert fit_note_counts({"a": ink, "b": ink}, 10, 50, -1, 2) is None
    assert fit_note_counts({"a": ink, "b": ink}, 10, 50, 2, -1) is None
    assert fit_note_counts({}, 10, 50, 2, 2) is None
    assert fit_note_counts({"a": blank, "b": blank}, 10, 50, 2, 2) is None
    assert fit_note_counts({"a": zero_w, "b": zero_w}, 10, 50, 2, 2) is None
    # Segment height < 2 * k
    assert fit_note_counts({"a": ink, "b": ink}, 10, 15, 3, 3) is None
    # Bot exceeds ink height
    assert fit_note_counts({"a": ink, "b": ink}, 10, 80, 2, 2) is None


def test_fit_note_counts_partial_side_when_other_missing_or_blank():
    top, bot, w = 0, 80, 16
    ink_a = _make_banded_ink(80, w, _even_bands(top, bot, 2, gap=8))
    blank = np.zeros((80, w), dtype=bool)

    res = fit_note_counts({"a": ink_a, "b": blank}, top, bot, 2, 2)
    assert res is not None
    assert list(res.keys()) == ["a"]
    _assert_cuts_in_gaps(res["a"], ink_a, top, bot, 2)

    res_missing = fit_note_counts({"a": ink_a}, top, bot, 2, 2)
    assert res_missing is not None
    assert list(res_missing.keys()) == ["a"]

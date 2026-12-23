# -*- coding: utf-8 -*-
"""嵌套小注并格（`impl/keben/jiazhu_split.nested_find`，`row_segment.nested_note_split`）。自己造墨图，不依赖真书。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.impl.keben import jiazhu_split as nn

H, W = 160, 180


def _img(blocks):
    """blocks＝[(y0, y1, x0, x1)]，画实心块（每块算一个字）。"""
    ink = np.zeros((H, W), bool)
    for y0, y1, x0, x1 in blocks:
        ink[y0:y1, x0:x1] = True
    return ink


def test_one_by_two_right_stacked():
    """左一个小字（占 0.69 格高）、右两个上下叠（「一／作」）：右列分两行，左列一行。"""
    got = nn.nested_find(_img([(5, 115, 15, 80), (20, 36, 100, 170), (68, 158, 100, 170)]))
    assert got is not None
    cx, cuts_a, cuts_b = got
    assert 80 < cx < 100
    assert cuts_b == [0.0, float(H)]
    assert len(cuts_a) == 3 and 36 <= cuts_a[1] <= 68 - 1
    assert cuts_a[1] == 68 - round(nn.NN_CUT_MARGIN * H) or 36 < cuts_a[1] < 68      # 最靠半格、落在白带里


def test_two_by_two():
    """2×2：两侧各自分行，行界可以错开。"""
    got = nn.nested_find(_img([(8, 76, 15, 85), (90, 170 - 12, 15, 85), (10, 28, 110, 170), (48, 150, 110, 170)]))
    assert got is not None
    _, cuts_a, cuts_b = got
    assert len(cuts_a) == 3 and len(cuts_b) == 3
    assert cuts_a[1] != cuts_b[1]


def test_whole_char_is_not_nested():
    """整字（一整块、或有一块通高的左右结构）不收。"""
    assert nn.nested_find(_img([(10, 150, 20, 160)])) is None
    assert nn.nested_find(_img([(5, 155, 15, 80), (10, 40, 100, 170), (60, 150, 100, 170)])) is None      # 左偏旁通高（病、肺型）


def test_no_vertical_gap():
    assert nn.nested_find(_img([(5, 115, 15, 120), (20, 36, 100, 170), (68, 158, 100, 170)])) is None


def test_default_off_and_hash_stable():
    """缺省关，不进 dump／参数哈希；开了才进。"""
    from open_guji_cv.steps.row_segment import RowSegmentParams
    base = RowSegmentParams()
    assert base.nested_note_split is False             # 2026-12-21 扫描：全唐文 053:104:7 有反例，不缺省开
    assert "nested_note_split" not in base.model_dump()
    assert RowSegmentParams(nested_note_split=True).model_dump().get("nested_note_split") is True

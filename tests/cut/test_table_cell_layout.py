"""表格一格切成字的新做法：候选、挑选、读序（`impl/table/cell_layout`、`one_char`）。"""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from open_guji_cv.impl.table import cell_layout as cl
from open_guji_cv.impl.table import one_char, table_cut


def _box(cx, cy, s=40):
    return (cx - s // 2, cy - s // 2, cx + s // 2, cy + s // 2)


def _draw(boxes, w=400, h=300):
    m = np.zeros((h, w), bool)
    for x0, y0, x1, y1 in boxes:                     # 「日」样的字，墨正好写满框
        m[y0:y1, x0:x1] = True
        for a, b in ((y0 + 6, (y0 + y1) // 2 - 3), ((y0 + y1) // 2 + 3, y1 - 6)):
            m[a:b, x0 + 6:x1 - 6] = False
    return m


def _seq(rows):
    return [(r.dir, r.big, r.boxes) for r in rows]


def test_pick_prefers_whole_char_over_halves():
    m = _draw([_box(100, 100)])
    whole = _box(100, 100)
    top, low = (80, 80, 120, 100), (80, 100, 120, 120)
    boxes = [top, whole, low]
    assert cl.pick(m, boxes, np.array([0.4, 0.95, 0.4])) == [1]
    assert cl.pick(m, boxes, np.array([0.95, 0.1, 0.95])) == [0, 2]
    assert cl.pick(m, [], np.zeros(0)) == []


def test_candidates_contain_every_char_of_plain_columns():
    gold = [_box(x, y) for x in (300, 240) for y in (50, 100, 150)]
    got = cl.candidates(_draw(gold), 42.0)
    assert set(gold) <= set(got)


def test_arrange_columns_right_to_left():
    a = [_box(300, y) for y in (50, 100, 150)]
    b = [_box(240, y) for y in (50, 100)]
    assert _seq(cl.arrange(b + a, 400, 42.0)) == [("v", False, a), ("v", False, b)]


def test_arrange_single_row_is_across():
    row = [_box(x, 50) for x in (330, 200, 70)]
    assert _seq(cl.arrange(row[::-1], 400, 42.0)) == [("h", False, row)]


def test_arrange_big_name_between_small_columns():
    """竖栏正中间的大字和两边小字不连读，自成一段。"""
    big = [_box(200, 80, 70), _box(200, 160, 70)]
    right = [_box(320, y) for y in (60, 110, 160)] + [_box(270, y) for y in (60, 110, 160)]
    left = [_box(120, y) for y in (60, 110)]
    rows = cl.arrange(left + big + right, 400, 42.0)
    assert [r.boxes for r in rows if r.big] == [big]
    assert [r.boxes for r in rows if not r.big] == [right[:3], right[3:], left]


def test_arrange_keeps_a_loose_middle_column_whole():
    """漢書 9 冊 58 頁一格，五条疏排的短行，中间一条正好在中线上，有的字窄、离两边远：不能只挑出那几个字当居中大字。"""
    cols = [[(470, 26, 532, 96), (459, 109, 523, 176), (477, 181, 525, 213), (470, 224, 527, 291)],
            [(364, 23, 422, 85), (359, 92, 443, 162), (368, 169, 433, 220), (381, 238, 430, 277)],
            [(270, 21, 319, 79), (254, 89, 336, 140), (266, 156, 318, 212), (256, 223, 338, 295)],
            [(178, 15, 239, 96), (182, 106, 230, 139), (175, 153, 226, 212), (185, 216, 243, 296)],
            [(84, 28, 137, 72), (83, 82, 160, 148)]]
    rows = cl.arrange([b for c in cols for b in c], 600, 70.0)
    assert _seq(rows) == [("v", False, c) for c in cols]


def test_patch_two_channels_centered():
    m = _draw([_box(100, 100), _box(150, 100)])
    p = one_char.patch(m, _box(100, 100))
    assert p.shape == (2, 48, 48) and p.dtype == np.uint8
    assert p[0].any() and p[1].any() and not p[1][:, :24].any()          # 邻字只在右边，进第二个通道
    assert one_char.patch(m, (0, 0, 60, 60)).shape == (2, 48, 48)        # 窗伸出格子外也行


@pytest.mark.parametrize("n", [3, 5])
def test_cut_with_judge_keeps_across_row_order(monkeypatch, n):
    """判官换成「框近方就是好」：整行横写的格从右到左编号，回到原图坐标不走样。"""
    W, H = 1600, 1200
    g = np.full((H, W), 255, np.uint8)
    xs = [1050 + 100 * i for i in range(n)]
    for x in xs:
        cv2.rectangle(g, (x, 200), (x + 59, 259), 0, 6)
        cv2.line(g, (x, 230), (x + 59, 230), 0, 6)
    monkeypatch.setattr(one_char, "score", lambda name, ps: np.array(
        [0.9 if p[0].any() and min(np.ptp(np.nonzero(p[0].any(0))), np.ptp(np.nonzero(p[0].any(1)))) >= 26 else 0.1 for p in ps]))
    q = [[W - 1 - x, y] for x, y in ((1000, 150), (1600, 150), (1600, 320), (1000, 320))]
    grid = {"v": 1, "strips": [{"i": 0, "kind": "table", "cells": [{"kind": "cell", "r": 0, "quad": q, "weak": False}]}]}
    cell = table_cut.cut_table_page(g, grid, table_cut.TableCutParams(judge="x"))[0]
    got = [W - ch.box[2] for ch in sorted(cell.chars, key=lambda ch: (ch.col, ch.seq))]
    assert len(got) == n and all(abs(a - b) <= 4 for a, b in zip(got, sorted(xs, reverse=True), strict=True))
    assert [ln.get("dir") for ln in cell.lines] == ["h"]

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


def test_restack_cuts_a_squeezed_stack():
    """窄格里「二十五」这样叠在一起、笔画相连的，没有空白可切：逐刀试，挑总分最高的一串。「二」的上一横和下面不相连，也要算在这一叠里。"""
    m = np.zeros((160, 200), bool)
    m[30:35, 110:140] = m[50:57, 100:150] = True                    # 二
    m[57:90, 122:128] = m[68:74, 100:150] = True                    # 十，竖笔上下都连着
    m[90:96, 104:146] = m[90:125, 122:128] = m[104:110, 106:144] = m[119:125, 98:152] = True    # 五
    gold = [(100, 30, 150, 57), (100, 57, 150, 90), (98, 90, 152, 125)]

    def score(boxes):
        return np.array([max(0.0, 1 - max(np.abs(np.subtract(b, g)).max() for g in gold[k:k + 1]) / 8) for b in boxes
                         for k in [int(np.argmin([np.abs(np.subtract(b, g)).max() for g in gold]))]])
    got, p = cl.restack(m, 60.0, score)
    got = sorted(set(got), key=lambda b: b[1])
    assert len(p) and all(any(np.abs(np.subtract(b, g)).max() <= 4 for b in got) for g in gold)
    asked = []
    spy = lambda bs: (asked.append(len(bs)), score(bs))[1]                                       # noqa: E731
    far = np.zeros_like(m)                                           # 不踏实的墨不在这一叠里：不切，一个也不问
    assert cl.restack(m, 60.0, spy, far)[0] == [] and asked == [0]
    assert len(cl.restack(m, 60.0, spy, m)[0]) == len(p)
    assert cl.restack(np.zeros((50, 50), bool), 40.0, lambda bs: np.zeros(len(bs)))[0] == []


def test_drop_bars_keeps_strokes():
    """混进格边的版框黑条去掉，字里的长竖留着。"""
    m = _draw([_box(150, 60), _box(150, 120)])
    m[40:165, 116:122] = True                                        # 挨着字的长竖，没有顶天立地
    bar = m.copy()
    bar[0:200, 4:24] = True
    assert (cl.drop_bars(m, 42.0, 200) == m).all()
    assert (cl.drop_bars(bar, 42.0, 200) == m).all()


def test_unsure_when_low_score_or_ink_left():
    a, b = _box(100, 60), _box(100, 120)
    m, boxes = _draw([a, b]), [a, b]
    assert cl.unsure(m, boxes, np.array([0.9, 0.9]), [0, 1]) is None and cl.unsure(m, [], np.zeros(0), []) is None
    low, miss = cl.unsure(m, boxes, np.array([0.9, 0.5]), [0, 1]), cl.unsure(m, boxes, np.array([0.9, 0.9]), [0])
    only_b = _draw([b])
    assert (low == only_b).all() and (miss == only_b).all()          # 标出来的正是第二个字
    assert (cl.unsure(m, boxes, np.array([0.1, 0.1]), []) == m).all()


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


def test_view_two_channels_centered():
    m = _draw([_box(100, 100), _box(146, 100)])
    p, size = one_char.view(m, _box(100, 100), 42.0)
    assert p.shape == (2, 64, 64) and p.dtype == np.uint8
    assert p[0].any() and p[1].any() and not p[1][:, :32].any()          # 邻字只在右边，进第二个通道
    assert abs(size) < 0.2                                               # 和字身差不多大
    assert one_char.view(m, (0, 0, 84, 84), 42.0)[1] == 1.0              # 大一倍
    assert one_char.view(m, (0, 0, 60, 60), 42.0)[0].shape == (2, 64, 64)  # 窗伸出格子外也行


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
        [0.9 if p[0].any() and min(np.ptp(np.nonzero(p[0].any(0))), np.ptp(np.nonzero(p[0].any(1)))) > 37 else 0.1 for p, _ in ps]))
    q = [[W - 1 - x, y] for x, y in ((1000, 150), (1600, 150), (1600, 320), (1000, 320))]
    grid = {"v": 1, "strips": [{"i": 0, "kind": "table", "cells": [{"kind": "cell", "r": 0, "quad": q, "weak": False}]}]}
    cell = table_cut.cut_table_page(g, grid, table_cut.TableCutParams(judge="x"))[0]
    got = [W - ch.box[2] for ch in sorted(cell.chars, key=lambda ch: (ch.col, ch.seq))]
    assert len(got) == n and all(abs(a - b) <= 4 for a, b in zip(got, sorted(xs, reverse=True), strict=True))
    assert [ln.get("dir") for ln in cell.lines] == ["h"]

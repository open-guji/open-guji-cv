# -*- coding: utf-8 -*-
"""`crop_fix`（Q12）：页图裁偏的列线修正。合成图：9 条竖线、凑数线落在字身上 / 版心并进外列 / 两列并一列。"""
from types import SimpleNamespace

import numpy as np

from open_guji_cv.impl.keben.crop_fix import fix_cropped
from open_guji_cv.seg.frame_types import VLine

H, W = 1200, 2000


class _Line:
    def __init__(self, y):
        self.y = y

    def y_at(self, _):
        return self.y


def _res(xs_new):
    v = [VLine(x_at_top=float(x), slope=0.0) for x in xs_new]
    return SimpleNamespace(verticals=v, verticals_straight=list(v), vline_filled=[False] * len(v), head_raise=[],
                           top=_Line(100.0), bottom=_Line(1100.0), height=H)


def _img(xs_new, fake=()):
    g = np.full((H, W), 255, np.uint8)
    for x in xs_new:
        if x in fake:
            continue
        xi = (W - 1) - int(x)
        g[100:1100, max(xi - 1, 0):xi + 2] = 0           # 连续界行
    for x in fake:                                         # 凑数线：只有几段字身
        xi = (W - 1) - int(x)
        for y in range(120, 1080, 200):
            g[y:y + 40, xi - 1:xi + 2] = 0
    return g


def test_fake_line_merged_and_edge_added():
    # 期望 8 列：真线 8 条（最左列被裁在页图外只剩 7 列）+ 凑数线 1 条夹出两条窄列
    xs = [90, 300, 510, 620, 720, 930, 1140, 1350, 1560]
    g = _img(xs, fake=(620,))
    r = _res(xs)
    out = fix_cropped(r, g, n_cols=8)
    assert out.get("merged") == 3 and out.get("edge") == "left"
    assert len(r.verticals) == 9 and float(r.verticals[-1].x_at(600.0)) == W - 1


def test_untouched_when_normal():
    xs = [90, 300, 510, 720, 930, 1140, 1350, 1560, 1770]
    g = _img(xs)
    r = _res(xs)
    assert fix_cropped(r, g, n_cols=8) == {}
    assert len(r.verticals) == 9


def test_banxin_split_from_wide_edge_col():
    xs = [30, 410, 610, 810, 1010, 1210, 1410, 1610, 1810]   # 外列 380 = 版心 180 + 正文 200
    g = _img(xs + [210])
    r = _res(xs)
    out = fix_cropped(r, g, n_cols=8)
    assert out == {"banxin": 1}
    assert len(r.verticals) == 10

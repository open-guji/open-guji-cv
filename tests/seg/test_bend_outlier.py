# -*- coding: utf-8 -*-
"""`fit_vlines_polyline(outlier_px)`（2026-12-22，脈經 5:46）：同页离群的折线退回同页中位位移。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.seg.frame_types import HLine, VLine
from open_guji_cv.seg.polyline import fit_vlines_polyline, fix_bend_outliers

W, H, TOP, BOT = 1500, 2400, 300, 2100


def _page(trail: bool = True):
    """6 条线，除第 3 条（内线）页顶 1/3 段没印线、旁边 25px 处有一串断续笔画（覆盖 ≈0.5）外，全是连续印线。"""
    mask = np.zeros((H, W), dtype=np.float64)
    xs = np.linspace(200, W - 200, 7)
    third = TOP + (BOT - TOP) // 3
    for i, x in enumerate(xs):
        xo = (W - 1) - int(round(x))
        if i == 3:
            mask[third:BOT, xo - 2:xo + 3] = 1.0
            if trail:
                for r0 in range(TOP, third, 60):                      # 字笔画：窄、断续（只在页顶一段
                    mask[r0:r0 + 30, xo + 25 - 2:xo + 25 + 3] = 1.0
        else:
            mask[TOP:BOT, xo - 2:xo + 3] = 1.0
    mask[TOP:TOP + 5, :] = 1.0
    mask[BOT - 5:BOT, :] = 1.0
    top = HLine(y_at_right=float(TOP + 2), slope=0.0, kind="top")
    bottom = HLine(y_at_right=float(BOT - 2), slope=0.0, kind="bottom")
    verts = [VLine(x_at_top=float(x), slope=0.0) for x in xs]
    return mask, top, bottom, verts, xs


def _fit(mask, top, bottom, verts):
    out, *_ = fit_vlines_polyline(mask, top, bottom, list(verts), W, H, w80_med_min=0)
    return out


def test_outlier_line_falls_back_to_page_median():
    mask, top, bottom, verts, xs = _page()
    out0 = _fit(mask, top, bottom, verts)
    y = float(TOP + 100)
    assert abs(out0[3].x_at(y) - xs[3]) > 15          # 拟合后：这条线页顶被笔画勾走
    binm = (mask > 0).astype(np.uint8)
    out1, n = fix_bend_outliers(out0, list(verts), top, bottom, binm, 20.0)
    assert n == 1 and out1[3].segments == 3
    for v, x in zip(out1, xs):
        assert abs(v.x_at(y) - x) <= 3                # 护栏后：每条线页顶都贴真线位


def test_off_and_real_rule_kept():
    mask, top, bottom, verts, xs = _page()
    out0 = _fit(mask, top, bottom, verts)
    binm = (mask > 0).astype(np.uint8)
    same, n = fix_bend_outliers(out0, list(verts), top, bottom, binm, 0.0)
    assert n == 0 and same is out0                    # 0＝关
    mask2, top2, bottom2, verts2, _ = _page(trail=False)
    o2 = _fit(mask2, top2, bottom2, verts2)
    _, n2 = fix_bend_outliers(o2, list(verts2), top2, bottom2, (mask2 > 0).astype(np.uint8), 20.0)
    assert n2 == 0

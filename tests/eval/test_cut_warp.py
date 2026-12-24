"""cut-2a-warp（`eval/benches/cut_warp`）：自造页图与列窗，只验漂移、渐变、偏移的量法。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.eval.benches import cut_warp as W
from open_guji_cv.seg.frame_types import VLine

H, WID = 1200, 400


def _cells(n=8, y0=100, step=120):
    return [{"kind": "char", "quad": [[0, y0 + i * step], [0, y0 + i * step], [0, y0 + i * step + 100], [0, y0 + i * step + 100]]}
            for i in range(n)]


def _page(drift_per_px=0.0):
    """竖直一列字：每个字格 100 行里涂一块 30 宽的墨，中心 x 随 y 线性漂移。"""
    ink = np.zeros((H, WID), bool)
    for c in _cells():
        y0 = int(c["quad"][0][1])
        for y in range(y0 + 20, y0 + 80):
            cx = 200 + drift_per_px * y
            ink[y, int(cx) - 15:int(cx) + 15] = True
    return ink


def _win(wtop=200.0, wbot=200.0):
    # 右原点 x_tr：图像 x=WID-1-x_tr。窗口中线固定在图像 x=200，宽度上 wtop 下 wbot
    def line(half_top, half_bot, sign):
        xt = WID - 1 - (200 + sign * half_top)
        xb = WID - 1 - (200 + sign * half_bot)
        return VLine(x_at_top=xt, slope=(xb - xt) / H)
    return {"left": line(wtop / 2, wbot / 2, -1), "right": line(wtop / 2, wbot / 2, +1), "top": 0.0, "bottom": float(H - 1)}


def test_straight_column_ok():
    m = W.col_metrics(_page(0.0), _win(), _cells())
    assert m and m["ok"] and m["drift"] < 0.01 and abs(m["off"]) < 0.01 and m["taper"] < 0.01


def test_drifting_ink_flagged():
    m = W.col_metrics(_page(0.05), _win(), _cells())          # 字轴每 20px 偏 1px：整列漂 ~50px＝窗宽 25%
    assert m and not m["ok"] and m["drift"] > W.DRIFT_OK


def test_taper_flagged():
    m = W.col_metrics(_page(0.0), _win(200, 150), _cells())
    assert m and m["taper"] > W.TAPER_OK and not m["ok"]


def test_too_few_cells_none():
    assert W.col_metrics(_page(0.0), _win(), _cells()[:2]) is None


def test_summarize_empty():
    assert W.summarize({})["track"] is None

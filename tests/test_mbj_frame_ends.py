# -*- coding: utf-8 -*-
"""朱楓林集列首尾字粘粗版框的四个书级开关（CV2 2026-11-30，12-03 起 frame_band_dense／frame_line_tail_all／b_margin 缺省开，e_fringe_max 仍缺省不限）。数据现造。

- 2e `cell_shrink.frame_band_dense` → `frame_band_inner(dense_walk=True)`：框带往字那边只延密行（＋至多 FRAME_BAND_FRINGE 行毛边）。
- 2e `cell_shrink.frame_line_tail_all` → `strip_frame_line(tail_all=True)`：「线外有墨」数到图块端。
- 2c `column_end.e_fringe_max` → `column_border_trim(e_fringe_max=…)`：上端 e 档过渡行太长只切到框末。
- 2c `column_end.b_margin` → `column_border_trim(b_margin=True)`：上端 b 档削到伸进边距的满宽段为止。
"""
from __future__ import annotations

import numpy as np

from open_guji_cv.clustering.extractor import FRAME_BAND_FRINGE, frame_band_inner, strip_frame_line
from open_guji_cv.impl.keben.column import column_border_trim
from open_guji_cv.steps.cell_shrink import CellShrinkParams
from open_guji_cv.steps.column_end import ColumnEndParams


# ── frame_band_dense ─────────────────────────────────────────────────────
def _col_foot(foot_rows: int):
    """列图：下框 y=200..209 满宽；框上方 foot_rows 行是粘着框的字脚（行墨 0.35、中间一段长横 0.3 列宽）。"""
    w = 150
    img = np.full((240, w), 255, np.uint8)
    img[200:210, :] = 0
    img[200 - foot_rows:200, 40:92] = 0                 # 52/150≈0.35：过第二档、不过密行档
    img[120:190, 60:70] = 0                             # 字身竖画（与框隔着白行，免得被认成字连框）
    return img


def test_dense_walk_keeps_glued_foot():
    img = _col_foot(9)
    _t, bot_old = frame_band_inner(img, bottom_hint=200)
    _t, bot_new = frame_band_inner(img, bottom_hint=200, dense_walk=True)
    assert bot_old == 191                               # 旧行为：字脚 9 行都并进框带，条带在字里截断
    assert bot_new == 200                               # 新：只到密行


def test_dense_walk_keeps_thin_fringe():
    img = _col_foot(FRAME_BAND_FRINGE)                  # 毛边不超过 FRAME_BAND_FRINGE 行：照旧当框
    assert frame_band_inner(img, bottom_hint=200, dense_walk=True)[1] == 200 - FRAME_BAND_FRINGE


# ── frame_line_tail_all ──────────────────────────────────────────────────
def _patch_two_lines():
    """列尾格图块：两段挨着的够宽横行（y=60、62，像「德」心的卧钩与点），下面还有一大块字墨。"""
    p = np.full((100, 120), 255, np.uint8)
    for y in (60, 62):
        p[y, 6:114:2] = 0                               # 覆盖 0.45、跨度满宽
    p[64:95, 30:90] = 0                                 # 线下面的字墨
    p[10:58, 50:60] = 0
    return p


def test_tail_all_keeps_ink_below():
    p = _patch_two_lines()
    old = strip_frame_line(p, 0.0, 100.0, 0.0, 120.0, bottom=True)
    new = strip_frame_line(p, 0.0, 100.0, 0.0, 120.0, bottom=True, tail_all=True)
    assert (old[64:95, 30:90] == 255).all()             # 旧行为：前一段只数到后一段，下面整块抹掉
    assert new is p                                     # 新：线外有大块墨，不是框线


def test_tail_all_still_strips_real_line():
    p = np.full((100, 120), 255, np.uint8)
    p[20:80, 40:80] = 0
    p[92:97, :] = 0                                     # 真框线贴底
    out = strip_frame_line(p, 0.0, 100.0, 0.0, 120.0, bottom=True, tail_all=True)
    assert (out[92:, :] == 255).all() and (out[20:80, 40:80] == 0).all()


# ── column_end：e_fringe_max、b_margin（只管上端）─────────────────────────
def _col_top(trans_rows: int, trans_x=(40, 75), margin_frame: bool = True):
    """列图（band=10..140）：顶上 0..7 行满宽框；接着 trans_rows 行过渡（行墨约 0.27）；再 6 行低平底；再往下是字。"""
    w, h = 150, 300
    img = np.full((h, w), 255, np.uint8)
    img[0:7, 0 if margin_frame else 10:w if margin_frame else 140] = 0
    a = 7
    img[a:a + trans_rows, trans_x[0]:trans_x[1]] = 0
    f = a + trans_rows
    img[f:f + 8, 70:76] = 0                             # 低平底（竖画，行墨约 0.05）
    img[f + 8:f + 120, 30:110] = 0                      # 字身
    m = (img < 128)
    margin = np.concatenate([m[:, :10], m[:, 140:]], axis=1).mean(axis=1)
    return img, margin


def test_e_fringe_cuts_only_bar():
    img, m = _col_top(14)
    (top_old, c_old), _ = column_border_trim(img, (10, 140), margin_profile=m)
    (top_new, c_new), _ = column_border_trim(img, (10, 140), margin_profile=m, e_fringe_max=4)
    assert c_old == c_new == "e"
    assert top_old == 21 and top_new == 7               # 旧：连粘着框的首字顶横 14 行一起切；新：只切框


def test_e_fringe_edge_touch_is_frame():
    """过渡行碰着文字带边（磨残的半截框）：照旧整段切。"""
    img, m = _col_top(14, trans_x=(10, 70))
    (top_new, _c), _ = column_border_trim(img, (10, 140), margin_profile=m, e_fringe_max=4)
    assert top_new == 21


def test_b_margin_strips_glued_frame():
    w, h = 150, 300
    img = np.full((h, w), 255, np.uint8)
    img[0:10, :] = 0                                    # 框 10 行、伸进两侧边距
    img[10:200, 40:110] = 0                             # 首字粘着框
    m = (img < 128)
    margin = np.concatenate([m[:, :10], m[:, 140:]], axis=1).mean(axis=1)
    (t_old, c_old), _ = column_border_trim(img, (10, 140), margin_profile=margin)
    (t_new, c_new), _ = column_border_trim(img, (10, 140), margin_profile=margin, b_margin=True)
    assert c_old == c_new == "b"
    assert t_old == 3 and t_new == 10


def test_params_default_on_hash_drops_off():
    """12-03 起 frame_band_dense／frame_line_tail_all／b_margin 缺省开：关着只在算指纹时去键，普通 dump 留关值（重建参数不落回缺省开）。"""
    d = CellShrinkParams().model_dump()
    assert d["frame_band_dense"] is True and d["frame_line_tail_all"] is True
    h = CellShrinkParams(frame_band_dense=False, frame_line_tail_all=False).model_dump(context={"hash": True})
    assert "frame_band_dense" not in h and "frame_line_tail_all" not in h
    assert CellShrinkParams(frame_band_dense=False).model_dump()["frame_band_dense"] is False
    e = ColumnEndParams().model_dump()
    assert e == {"ink_threshold": 128, "b_margin": True}
    off = ColumnEndParams(b_margin=False)
    assert off.model_dump() == {"ink_threshold": 128, "b_margin": False}
    assert off.model_dump(context={"hash": True}) == {"ink_threshold": 128}
    assert ColumnEndParams(e_fringe_max=4).model_dump() == {"ink_threshold": 128, "e_fringe_max": 4, "b_margin": True}

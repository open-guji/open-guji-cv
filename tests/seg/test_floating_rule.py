"""2b `side_cut`：框线不贴窗口缘（与边之间隔着一段白）也要认成框线（CV2 2026-12-24，朱楓林集册2 第 9 列：粗版框离窗口缘 45–65px，
旧判据只认贴缘线，线被当字留下、框进字框）。自造数据。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.seg.side_cut import side_cut_points, side_rule_inner_edge


def _col(w=215, h=1200, rule_x=(50, 68), text=(90, 190), margin_ink=0.0) -> np.ndarray:
    g = np.full((h, w), 255, np.uint8)
    g[:, rule_x[0]:rule_x[1]] = 0                     # 粗框线
    rng = np.random.default_rng(0)
    for y in range(80, h - 80, 110):                  # 字：一串横竖笔
        g[y:y + 90, text[0]:text[1]][rng.random((90, text[1] - text[0])) < 0.45] = 0
    return g


def test_floating_rule_is_found_and_cut_after_it():
    g = _col()
    prof = (g[60:-60] < 128).mean(axis=0)
    assert side_rule_inner_edge(prof, "L") >= 66        # 线身 50–67，越过线结束
    xl, xr = side_cut_points(g, 0, g.shape[0])
    assert xl >= 68, "切点要在框线之后，框线不进字框"


def test_edge_touching_rule_unchanged():
    g = _col(rule_x=(0, 14))
    prof = (g[60:-60] < 128).mean(axis=0)
    assert 12 <= side_rule_inner_edge(prof, "L") <= 20


def test_plain_text_window_without_rule_not_treated_as_rule():
    g = np.full((1200, 160), 255, np.uint8)
    rng = np.random.default_rng(1)
    for y in range(80, 1100, 110):
        g[y:y + 90, 30:130][rng.random((90, 100)) < 0.45] = 0   # 字密度 0.45，投影到不了 0.6
    prof = (g[60:-60] < 128).mean(axis=0)
    assert side_rule_inner_edge(prof, "L") == 0 and side_rule_inner_edge(prof, "R") == 0


def test_floating_rule_sides_only_floating():
    from open_guji_cv.seg.side_cut import floating_rule_sides
    assert floating_rule_sides(_col(), 0, 1200) == (True, False)             # 线离左缘 50px：浮线
    assert floating_rule_sides(_col(rule_x=(0, 14)), 0, 1200) == (False, False)   # 贴缘线不算浮线
    g = np.full((1200, 160), 255, np.uint8)
    rng = np.random.default_rng(1)
    for y in range(80, 1100, 110):
        g[y:y + 90, 30:130][rng.random((90, 100)) < 0.45] = 0
    assert floating_rule_sides(g, 0, 1200) == (False, False)                  # 纯字窗口


def test_band_follows_floating_rule_cut():
    """浮线：文字带收到线内侧切点（窗口不再带着线外白边，字不偏在窗口一侧）；贴缘线的文字带不动。"""
    from open_guji_cv.steps.column_band import ColumnBandParams, band_and_strip
    from types import SimpleNamespace as NS
    w = NS(border_top_in_column=0.0, border_bottom_in_column=1200.0)
    p = ColumnBandParams()
    (b0, b1), cut, _ = band_and_strip(p, w, _col())
    assert cut is not None and b0 >= cut[0] >= 68 and b1 <= 215
    (c0, _c1), _cut2, _ = band_and_strip(p, w, _col(rule_x=(0, 14)))
    assert c0 < 20

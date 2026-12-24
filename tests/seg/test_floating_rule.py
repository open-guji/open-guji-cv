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


# ── 端到端：带浮线的边列，文字带收窄后夹注判据的结果（比格是整框还是半框）──────────────────────
# 实际出事的是 jiazhu_split 的單行小注判据读「窗口」：窗口 229 宽、字偏右时整字被判 a 半格。这里用 `band_and_strip`
# 真产出的文字带和抹白图，切成格后跑同一组判据（gap_center／solo_notes），既要整字不被判夹注，也要真夹注照样认出。
REF_W = 148.5


def _edge_col(kind: str, w=229, h=1200, rule_x=(50, 68), period=110) -> np.ndarray:
    g = np.full((h, w), 255, np.uint8)
    g[:, rule_x[0]:rule_x[1]] = 0
    rng = np.random.default_rng(3)
    spans = {"whole": [(110, 190)],                    # 整字：约 0.54 个列距宽（窄字），居在线内侧
             "pair": [(80, 138), (150, 208)],          # 双行夹注：两个子列，中缝 12px
             "solo": [(150, 208)]}[kind]               # 單行小注：只有右子列
    for y in range(90, h - 90, period):
        for x0, x1 in spans:
            g[y:y + 90, x0:x1][rng.random((90, x1 - x0)) < 0.55] = 0
    return g


def _cells(kind: str):
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.column_band import ColumnBandParams, band_and_strip
    g = _edge_col(kind)
    w = NS(border_top_in_column=0.0, border_bottom_in_column=float(g.shape[0]))
    (b0, b1), cut, img = band_and_strip(ColumnBandParams(), w, g)
    patches = {i + 1: img[y:y + 100, b0:b1] for i, y in enumerate(range(85, g.shape[0] - 100, 110))}
    return (b0, b1), patches


def _flags(patches):
    from open_guji_cv.impl.keben import jiazhu_split as jz
    pair = {p for p, x in patches.items() if jz.gap_center(x, REF_W) is not None}
    solo = set(jz.solo_notes(patches, {p: 0.0 for p in pair}, REF_W))
    return pair, solo


def test_whole_chars_next_to_floating_rule_stay_whole_cells():
    (b0, b1), patches = _cells("whole")
    assert b0 >= 68 and b1 - b0 <= 160                       # 文字带收到线内侧，不再是 229 的整窗
    pair, solo = _flags(patches)
    assert not pair and not solo, f"整字被判夹注：pair={sorted(pair)} solo={sorted(solo)}"


def test_whole_chars_with_unnarrowed_window_would_be_solo_flagged():
    """对照：文字带还是整窗（旧行为），同样的字就被判成 a 半格——说明上一条测的是这个回归。"""
    from open_guji_cv.steps.column_band import ColumnBandParams, band_and_strip
    from types import SimpleNamespace as NS
    g = _edge_col("whole")
    w = NS(border_top_in_column=0.0, border_bottom_in_column=float(g.shape[0]))
    _b, _cut, img = band_and_strip(ColumnBandParams(), w, g)
    patches = {i + 1: img[y:y + 100, 0:229] for i, y in enumerate(range(85, g.shape[0] - 100, 110))}
    _pair, solo = _flags(patches)
    assert solo, "整窗下整字应被當成單行小注（这条是对照，失败说明判据变了，上一条要重新审）"


def test_true_jiazhu_next_to_floating_rule_still_detected():
    _bands, pair_patches = _cells("pair")
    pair, _solo = _flags(pair_patches)
    assert len(pair) >= len(pair_patches) - 1, f"双行夹注被压成整框：{sorted(pair)}"
    _bands, solo_patches = _cells("solo")
    _pair, solo = _flags(solo_patches)
    assert len(solo) >= len(solo_patches) - 1, f"單行小注被压成整框：{sorted(solo)}"

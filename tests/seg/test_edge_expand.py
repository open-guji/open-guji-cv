"""2a `column_warp.edge_expand`（列窗外扩）与 2b `side_cut_keep_blobs`（切点不切进字笔）——自造数据（CV2 2026-12-03）。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.seg.edge_expand import MARGIN_FRAC, edge_overhang, expand_windows, shift_vline
from open_guji_cv.seg.frame_types import VLine
from open_guji_cv.seg.side_cut import keep_blob_cut, side_cut_points
from open_guji_cv.seg.warp import ColumnWindow

W, H = 1000, 800                    # 半页宽 500，外扩上限 0.03×500＝15px


def _win(x_left_old: int = 300, x_right_old: int = 400) -> ColumnWindow:
    """窗在原图 [300, 400]（左原点）；规范空间 x_tr = W-1-x，左线 x 较大。"""
    return ColumnWindow(col=1, left=VLine(W - 1 - x_left_old, 0.0), right=VLine(W - 1 - x_right_old, 0.0),
                        top_y=10.0, bottom_y=H - 10.0, border_top_y=10.0, border_bottom_y=H - 10.0, raised=False)


def _page() -> np.ndarray:
    return np.full((H, W), 255, np.uint8)


def test_shift_vline_moves_x_only():
    v = shift_vline(VLine(100.0, 0.01), 5.0)
    assert (v.x_at_top, v.slope) == (105.0, 0.01)


def test_overhang_right_blob_crossing_window_edge():
    g = _page()
    g[200:260, 360:412] = 0         # 字块：窗内 40px、越过右沿（原图 x=400）12px
    left, right = edge_overhang(g, _win(), max_px=15.0)
    # 窗在规范空间里 right 线（x_tr 小）对应原图右沿：原图右侧越界 12px → 记在 right
    assert 10 <= right <= 14 and left == 0.0


def test_overhang_ignores_thin_rule_and_neighbour_glyph():
    g = _page()
    g[:, 399:402] = 0               # 贴窗沿的竖线（界行）：窄且高
    g[300:360, 405:460] = 0         # 邻列的字：整块在窗外，不跨窗沿
    assert edge_overhang(g, _win(), max_px=15.0) == (0.0, 0.0)


def test_overhang_ignores_blob_mostly_outside():
    g = _page()
    g[200:260, 395:450] = 0         # 邻列的字探进窗 5px、大头在窗外
    assert edge_overhang(g, _win(), max_px=15.0)[1] == 0.0


def test_expand_windows_moves_window_and_avoids_seal():
    g = _page()
    g[200:260, 360:412] = 0
    w1, w2 = _win(), _win()
    assert expand_windows(g, [w1], 0.03) == 1
    gain = w1.right.x_at_top
    assert (W - 1 - 400) - gain >= 12                      # 窗右沿向外（原图右侧）挪了 ≥12px
    assert (W - 1 - 400) - gain <= 15 + 1e-6               # 不超过上限
    # 与印章矩形相交的列不动
    assert expand_windows(g, [w2], 0.03, avoid=[(W - 1 - 420, 0, W - 1 - 380, H)]) == 0
    assert w2.right.x_at_top == W - 1 - 400
    assert MARGIN_FRAC > 0


def test_expand_windows_off_when_cap_tiny():
    g = _page()
    g[200:260, 360:412] = 0
    assert expand_windows(g, [_win()], 0.0) == 0


def _col(w: int = 200, h: int = 900) -> np.ndarray:
    return np.full((h, w), 255, np.uint8)


def test_keep_blob_cut_extends_over_straddling_stroke():
    raw = _col()
    raw[200:300, 100:140] = 0       # 字左半
    raw[200:300, 150:176] = 0       # 字右半（和左半隔缝，连着右侧的竖笔）
    raw[200:300, 100:176] |= 0
    ink = (raw < 128)[:, ::-1]      # 右侧贴 0 位
    # 原切点落在笔画里（离右缘 40px，保留 [40, …)），框线在最外 4 列
    new = keep_blob_cut(ink, 4, 40, area_min=100.0, max_h=0.12)
    assert new <= 24                # 外移到包住 x∈[150,176) 的那块（离右缘 24px）


def test_side_cut_keep_blobs_default_unchanged():
    raw = _col(w=180, h=1200)
    raw[:, 0:3] = 0
    raw[300:400, 60:100] = 0
    raw[300:400, 120:150] = 0
    a = side_cut_points(raw, 0, 1200)
    b = side_cut_points(raw, 0, 1200, keep_blobs=False)
    assert a == b


def test_expand_windows_min_gain_skips_small_overhang():
    """edge_expand_min（脉经 GUJI-788）：越界量小于最小外扩量的列不动，够大的照动。"""
    g = _page()
    g[200:260, 360:412] = 0                                # 越界 12px（半页宽 500 的 0.024）
    assert expand_windows(g, [_win()], 0.03, min_gain_frac=0.03) == 0     # 要求 ≥15px：不动
    w = _win()
    assert expand_windows(g, [w], 0.03, min_gain_frac=0.01) == 1          # 要求 ≥5px：动
    assert expand_windows(g, [_win()], 0.03) == 1                          # 缺省沿用 MIN_GAIN_FRAC

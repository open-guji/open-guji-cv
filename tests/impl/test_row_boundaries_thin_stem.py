"""`row_boundaries._snap_thin_stem_to_gap` 单元测试（全唐文 001:152:c8 鱗／八 竖笔被切）。"""
import numpy as np

from open_guji_cv.impl.keben import row_boundaries as rb


def test_snap_thin_stem_moves_into_zero_gap():
    raw = np.zeros(800, dtype=np.float64)
    raw[100:260] = 40.0       # slot 0 char
    raw[260:290] = 10.0       # 30px vertical stem (10 / 340 = 2.9% <= 6%)
    # 290..320 pure zero-ink gap (30px >= 0.08 * 195 = 15px)
    raw[320:460] = 40.0       # slot 1 jiazhu/char
    bounds = [60.0, 260.0, 460.0]
    out = rb._snap_thin_stem_to_gap(bounds, raw, period=195.0, col_w=340.0, lo_ratio=0.7, hi_ratio=1.5)
    assert out == [60.0, 292.0, 460.0]


def test_snap_thin_stem_does_not_cross_horizontal_stroke():
    raw = np.zeros(800, dtype=np.float64)
    raw[100:255] = 40.0       # upper char blocks upward walk
    raw[255:265] = 10.0
    raw[265:270] = 80.0       # horizontal bar (> 6% of 340 = 20.4) blocks downward walk
    raw[320:460] = 40.0
    bounds = [60.0, 260.0, 460.0]
    out = rb._snap_thin_stem_to_gap(bounds, raw, period=195.0, col_w=340.0, lo_ratio=0.7, hi_ratio=1.5)
    assert out == bounds


def test_snap_thin_stem_respects_height_bounds():
    raw = np.zeros(800, dtype=np.float64)
    raw[50:260] = 40.0        # upper char blocks upward walk
    raw[260:295] = 10.0       # moving to 297 makes lower 410-297=113 < 0.7*195=136.5 -> reject
    bounds = [10.0, 260.0, 410.0]
    out = rb._snap_thin_stem_to_gap(bounds, raw, period=195.0, col_w=340.0, lo_ratio=0.7, hi_ratio=1.5)
    assert out == bounds


def test_snap_thin_stem_leaves_zero_row_and_endpoints():
    raw = np.zeros(600, dtype=np.float64)
    raw[0:30] = 10.0
    raw[550:590] = 10.0
    bounds = [10.0, 200.0, 560.0]
    out = rb._snap_thin_stem_to_gap(bounds, raw, period=195.0, col_w=340.0, lo_ratio=0.7, hi_ratio=1.5)
    assert out == bounds

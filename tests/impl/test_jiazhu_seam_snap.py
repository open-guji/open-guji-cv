"""`jiazhu_split.snap_seams`（`row_segment.jiazhu_seam_snap`，KX 2026-12-09）：补进夹注段、缝取墨中点的格，缝吸到上下量到的缝中位数。"""
from open_guji_cv.impl.keben import jiazhu_split as js


def test_off_seam_snapped_to_neighbours():
    measured = {1: 95.0, 2: 93.0, 4: 97.0, 5: 94.0}
    runs = {**measured, 3: 42.5}          # 第 3 格右行已空，中点缝落在左行字里
    assert js.snap_seams(runs, measured, tol=19.0) == {3: 94.5}


def test_close_seam_untouched():
    measured = {1: 95.0, 2: 93.0, 4: 97.0}
    runs = {**measured, 3: 88.0}
    assert js.snap_seams(runs, measured, tol=19.0) == {}


def test_measured_cells_never_moved():
    measured = {1: 95.0, 2: 40.0, 3: 96.0, 4: 94.0}
    assert js.snap_seams(dict(measured), measured, tol=19.0) == {}


def test_needs_two_measured_neighbours_in_run():
    measured = {1: 95.0, 9: 94.0}
    runs = {1: 95.0, 5: 40.0}                   # 9 不在段里，±3 格内只有 1 个可比
    assert js.snap_seams(runs, measured, tol=19.0) == {}


def _pair_with_rule(h=100, w=190, seam=95):
    import numpy as np
    p = np.full((h, w), 255, np.uint8)
    p[20:80, 20:70] = 0                         # 左行小字
    p[20:80, 120:170] = 0                       # 右行小字
    p[5:95, seam - 1:seam + 2] = 0              # 中间书名框竖边（贴着缝）
    return p


def test_rule_cell_next_to_run_joins_run():
    measured = {2: 95.0, 3: 94.0, 4: 96.0}
    runs = dict(measured)
    out = js.rule_split_cells(runs, measured, {1: _pair_with_rule()}, cands={1}, ink_threshold=128)
    assert out == {1: 95.0}


def test_rule_cell_far_from_run_untouched():
    measured = {5: 95.0, 6: 94.0, 7: 96.0}
    runs = dict(measured)
    assert js.rule_split_cells(runs, measured, {1: _pair_with_rule()}, cands={1}, ink_threshold=128) == {}


def test_whole_char_without_rule_untouched():
    import numpy as np
    p = np.full((100, 190), 255, np.uint8)
    p[10:90, 30:160] = 0                        # 整块大字，没有竖线
    measured = {2: 95.0, 3: 94.0}
    assert js.rule_split_cells(dict(measured), measured, {1: p}, cands={1}, ink_threshold=128) == {}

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

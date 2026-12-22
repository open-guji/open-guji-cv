"""period_sparse_max（2026-12-22，CV2）：近空页（卷题页只有一列有字）估值偏离书级先验也不回拉。"""
import numpy as np

from open_guji_cv.impl.keben.row_boundaries import count_usable_columns
from open_guji_cv.steps.column_geometry import ColumnGeometryParams


def _col(n=2500, runs=()):
    p = np.zeros(n)
    for a, b in runs:
        p[a:b] = 60.0                                   # 有墨行（列宽 200 → 阈值 16）
    return p


def test_count_usable_columns_ignores_page_marks():
    full = _col(runs=[(y, y + 60) for y in range(100, 2400, 120)])        # 满列字
    title = _col(runs=[(y, y + 60) for y in range(100, 1100, 90)])          # 只有题名几字
    marks = _col(runs=[(50, 90), (2400, 2440)])                              # 只有页首／页尾记号：内容段被撑成整列，有墨行很少
    blank = _col()
    projs = [full, title, marks, blank]
    n = count_usable_columns(projs, [(0, 2500)] * 4, [200] * 4)
    assert n == 2                                                             # full、title；marks 与 blank 不计


def test_default_on_and_not_in_dump():
    assert ColumnGeometryParams().period_sparse_max == 2
    assert "period_sparse_max" not in ColumnGeometryParams().model_dump()
    d = ColumnGeometryParams(period_sparse_max=0).model_dump()
    assert d["period_sparse_max"] == 0

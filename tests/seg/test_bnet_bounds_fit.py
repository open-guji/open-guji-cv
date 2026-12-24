# -*- coding: utf-8 -*-
"""字间判官挪线后的格线条数护栏（`row_segment._bnet_bounds_fit`，脉经 2:69／3:18 整页 ValueError，v0.12.17 起）。

试切结果的 `boundaries` 可能比 `n_body + n_raised + 1` 多（DP 之外再拆出的格）；判官在它上面挪线后原先整条当
`grid_bounds` 重切，`segment_column` 抛「grid_bounds 要 N 条格线，给了 M」。条数对不上就不挪线。
"""
from __future__ import annotations

import numpy as np
import pytest

from open_guji_cv.impl.keben import row_boundaries as RB
from open_guji_cv.steps.row_segment import _bnet_bounds_fit


def test_fit_when_count_matches_and_monotone():
    nb = [100.0 + 120 * i for i in range(21)]          # 20 格正文
    assert _bnet_bounds_fit(nb, 20, 0)
    assert _bnet_bounds_fit(nb, 19, 1)                 # 抬头 1 格 + 正文 19 格


def test_not_fit_when_extra_boundary():
    """脉经 2:69 第 5 列：n_body=20，试切多拆出 2 格，boundaries 22 条 → 不能当格线重切。"""
    nb = [100.0 + 100 * i for i in range(22)]
    assert not _bnet_bounds_fit(nb, 20, 0)
    assert not _bnet_bounds_fit(nb[:-2], 20, 0)        # 少了也不行


def test_not_fit_when_not_monotone():
    nb = [100.0 + 120 * i for i in range(21)]
    nb[7] = nb[6] - 1.0
    assert not _bnet_bounds_fit(nb, 20, 0)


def test_segment_column_still_rejects_wrong_grid_bounds_count():
    """契约不变：segment_column 对条数不对的 grid_bounds 仍然报错（护栏在调用处，不放宽这里）。"""
    img = np.full((2600, 200), 255, np.uint8)
    img[::120, 40:160] = 0
    with pytest.raises(ValueError, match="grid_bounds 要 21 条格线，给了 22"):
        RB.segment_column(img, period=120.0, n_body_slots=20, n_raised=0, border_top=0.0, border_bottom=2500.0,
                          ref_w=120.0, grid_bounds=[100.0 + 100 * i for i in range(22)])

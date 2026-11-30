"""row_segment.blank_column_grid：空栏列（无字墨）DP 无解时出等分空格网（脉经第 1 册 p8 空栏页，2026-11-30）。"""
from types import SimpleNamespace

import numpy as np

from open_guji_cv.impl.keben import row_boundaries as RB
from open_guji_cv.steps.row_segment import RowSegmentParams, _blank_column, _blank_grid


def _gc(h=3200, w=190):
    return SimpleNamespace(content_x=(4.0, w - 4.0), border_top=0.0, border_bottom=float(h))


def test_blank_column_judge():
    g = np.full((3200, 190), 255, np.uint8)
    g[500:510, 50:60] = 0                      # 一点墨渣
    assert _blank_column(g, _gc(), 183.0, 128)
    g[1000:1012, 30:160] = 0                   # 「一」：130×12＝1560px
    assert not _blank_column(g, _gc(), 183.0, 128)


def test_blank_grid_cells():
    r = _blank_grid(RB, _gc(), 20, 190)
    assert len(r.cells) == 20 and all(c.kind == "blank" for c in r.cells)
    assert r.boundaries[0] == 0.0 and r.boundaries[-1] == 3200.0
    assert [c.slot for c in r.cells] == list(range(1, 21))


def test_switch_off_not_in_dump():
    assert "blank_column_grid" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(blank_column_grid=True).model_dump()["blank_column_grid"] is True

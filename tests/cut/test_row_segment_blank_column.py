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


def test_default_on_keeps_hash():
    """缺省开（11-30）：没写、写 false 的书指纹同缺省关时；显式写 true 的书进指纹（要重切空栏列的册）。"""
    from open_guji_cv.core.engine import params_hash
    a, off, on = RowSegmentParams(), RowSegmentParams(blank_column_grid=False), RowSegmentParams(blank_column_grid=True)
    assert a.blank_column_grid is True
    assert "blank_column_grid" not in a.model_dump()
    assert params_hash(a) == params_hash(off) != params_hash(on)
    assert on.model_dump()["blank_column_grid"] is True
    assert type(off)(**off.model_dump()).blank_column_grid is False      # 普通 dump 留着 false，重建不落回缺省开


def test_blank_column_bars_skip():
    """blank_column_bars：界行／虚线框边（细长竖条、框角连笔）不算字墨；真字（「一」「十」）仍不判空（汉书 27:119:6）。"""
    g = np.full((3200, 190), 255, np.uint8)
    g[300:560, 150:172] = 0
    g[300:560, 152:170] = 255                  # 空心长框边：外接框高 1.4 倍字宽、笔画填充低
    g[800:1000, 10:15] = 0                     # 细长竖线 5×200（高 ≥0.6 倍字宽）
    assert not _blank_column(g, _gc(), 183.0, 128)                  # 缺省：连通墨 ≥ 0.03 倍字宽²，不判空
    assert _blank_column(g, _gc(), 183.0, 128, skip_bars=True)      # 去竖条后判空
    g[1500:1512, 30:160] = 0                   # 「一」
    assert not _blank_column(g, _gc(), 183.0, 128, skip_bars=True)
    h = np.full((3200, 190), 255, np.uint8)
    h[1000:1120, 80:92] = 0; h[1050:1062, 40:150] = 0               # 「十」：竖笔宽 12px、高 120 < 0.6×183 的有笔画字形不当竖条
    assert not _blank_column(h, _gc(), 183.0, 128, skip_bars=True)


def test_blank_column_bars_default_on_keeps_hash():
    from open_guji_cv.core.engine import params_hash
    a, off = RowSegmentParams(), RowSegmentParams(blank_column_bars=False)
    assert a.blank_column_bars is True and "blank_column_bars" not in a.model_dump()
    assert off.model_dump()["blank_column_bars"] is False and type(off)(**off.model_dump()).blank_column_bars is False
    assert params_hash(a) != params_hash(off)

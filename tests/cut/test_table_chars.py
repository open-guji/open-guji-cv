"""表格页适配器（impl/table/table_chars.py）：table_cells → PageChars 合成列与字块。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.impl.table.table_chars import table_page_chars
from open_guji_cv.core.table_cols import table_col_id
from open_guji_cv.clustering.ids import parse_id, is_table_col
from open_guji_cv.core.spec import parse_key
from tests.cut.test_table_cut import W, _glyph, _grid, _page


def _two_cell_page():
    g = _page()
    cells = [(1000, 100, 1500, 400), (1000, 400, 1500, 700)]
    _glyph(g, 1200, 200)
    _glyph(g, 1200, 500)
    grid = _grid(cells)
    grid["vlines"] = [{"a": W - 1 - 1500, "b": 0.0, "yc": 400.0, "occ": [[90, 710]]}, {"a": W - 1 - 1000, "b": 0.0, "yc": 400.0, "occ": []}]
    grid["strips"][0].update(ia=0, ib=1)
    return g, grid


def test_adapter_synthetic_columns_and_patches():
    g, grid = _two_cell_page()
    pc, patches, _ = table_page_chars("tbook", 7, g, grid, col_x={1: 12.0})
    cols = [c.col for c in pc.columns]
    assert cols and all(is_table_col(c) for c in cols)
    assert cols == sorted(cols) and len(cols) == 2                      # 两个有字格各一条短列
    r = pc.columns[0].chars[0]
    cid = parse_id(r.id)
    assert (str(cid.page), cid.col) == ("7", cols[0]) and r.cell_type == "char" and "table" in r.flags
    assert parse_key(r.patch_key)[:2] == (7, cols[0]) and r.patch_key in patches
    assert patches[r.patch_key].size > 0
    assert pc.strip_x == {"101": float(W - 1 - 1500)} and pc.col_x == {"1": 12.0}
    assert cols == [table_col_id(1, 1, 1, 1), table_col_id(1, 1, 2, 1)]


def test_adapter_none_when_no_grid():
    assert table_page_chars("b", 1, _page(), None) is None
    assert table_page_chars("b", 1, _page(), {"error": "x"}) is None

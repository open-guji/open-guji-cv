"""备选表行跟着版框平移（row_segment._alt_row_follow）：带下框锚点的行，下框距列图底没变就整体平移 y（＝列图增高量），其余同旧规矩。"""
from open_guji_cv.steps.row_segment import LAYOUT_CUTS_H_TOL, _alt_row_follow


def _cells_row(**kw):
    r = {"col_h": 1000, "cells": [{"slot": 1, "sub": None, "kind": "char", "x0": 5.0, "x1": 90.0, "y0": 10.0, "y1": 60.0},
                                  {"slot": 2, "sub": None, "kind": "char", "x0": 5.0, "x1": 90.0, "y0": 60.0, "y1": 110.0}]}
    r.update(kw)
    return r


def test_no_anchor_keeps_old_rule():
    r = _cells_row()
    assert _alt_row_follow(r, 1000 + LAYOUT_CUTS_H_TOL, 980.0)["row"] is r
    assert _alt_row_follow(r, 1000 + LAYOUT_CUTS_H_TOL + 1, 980.0) is None


def test_anchor_same_geometry_untouched():
    r = _cells_row(border_bottom=980.0)
    f = _alt_row_follow(r, 1000, 980.0)
    assert f["dy"] == 0.0 and f["row"] is r


def test_top_grew_shifts_cells():
    r = _cells_row(border_bottom=980.0)
    f = _alt_row_follow(r, 1040, 1020.0)  # 列图顶端多 40px，下框距底仍 20
    assert f["dy"] == 40.0 and f["row"]["col_h"] == 1040
    assert [(c["y0"], c["y1"]) for c in f["row"]["cells"]] == [(50.0, 100.0), (100.0, 150.0)]
    assert r["cells"][0]["y0"] == 10.0  # 不改原行


def test_bottom_moved_not_applied():
    r = _cells_row(border_bottom=980.0)
    assert _alt_row_follow(r, 1040, 1000.0) is None
    # 下框动了但列图高仍在容差内：照旧套（不平移）
    assert _alt_row_follow(r, 1003, 1010.0)["row"] is r


def test_anchor_missing_in_gate_falls_back():
    r = _cells_row(border_bottom=980.0)
    assert _alt_row_follow(r, 1040, None) is None
    assert _alt_row_follow(r, 1000, None)["row"] is r


def test_cuts_endpoints_stay_on_column_edges():
    r = {"col_h": 1000, "cuts": [0.0, 200.0, 400.0, 1000.0], "border_bottom": 980.0}
    f = _alt_row_follow(r, 1040, 1020.0)
    assert f["row"]["cuts"] == [0.0, 240.0, 440.0, 1040.0]

"""钉子不进指纹，已跑过的页钉子变了要判过期（engine._unapplied_pins）：没用上／格号或框不符／钉子已撤而产物仍带旗。"""
from types import SimpleNamespace

from open_guji_cv.core.engine import Engine

PIN = [{"slot": 1, "kind": "char", "x0": 0.0, "x1": 100.0, "y0": 10.0, "y1": 90.0},
       {"slot": 2, "kind": "char", "x0": 0.0, "x1": 100.0, "y0": 100.0, "y1": 180.0}]


def _col(col, flags=("manual_cells",), cells=PIN):
    return {"col": col, "flags": list(flags), "cells": [dict(c) for c in cells]}


def _eng(monkeypatch, pins, cols, gate=None):
    monkeypatch.setattr("open_guji_cv.feedback.lookup.resolved_manual_cells", lambda book: pins)
    raw = {"cells": {"columns": cols}}
    return SimpleNamespace(book=SimpleNamespace(id="b"), _pcache={},
                           store=SimpleNamespace(read_raw=lambda b, s, k: (gate if s == "column_geometry" else raw)))


def _step(sid="row_segment"):
    return SimpleNamespace(spec=SimpleNamespace(id=sid))


def test_new_pin_on_already_pinned_page(monkeypatch):
    e = _eng(monkeypatch, {(50, 8): PIN, (50, 1): PIN}, [_col(8), _col(1, flags=())])
    assert Engine._unapplied_pins(e, _step(), 50) == [1]


def test_all_pins_applied_or_no_pins_unchanged(monkeypatch):
    e = _eng(monkeypatch, {(50, 8): PIN}, [_col(8)])
    assert Engine._unapplied_pins(e, _step(), 50) == []
    e = _eng(monkeypatch, {(50, 8): PIN}, [_col(8, flags=())])
    assert Engine._unapplied_pins(e, _step(), 51) == []        # 本页没钉子也没带旗的列：与以前相同
    e = _eng(monkeypatch, {}, [_col(8)])
    assert Engine._unapplied_pins(e, _step(), 50) == []        # 本册没钉子（或读不到）：不动


def test_other_steps_ignored(monkeypatch):
    e = _eng(monkeypatch, {(50, 1): PIN}, [])
    assert Engine._unapplied_pins(e, _step("cell_shrink"), 50) == []


def test_pin_col_outside_gate_not_counted(monkeypatch):
    gate = {"column_geometry": {"columns": [{"col": 8}]}}      # 闸里没有第 1 列：钉子套不上、永不打旗
    e = _eng(monkeypatch, {(50, 8): PIN, (50, 1): PIN}, [_col(8), _col(1, flags=())], gate)
    assert Engine._unapplied_pins(e, _step(), 50) == []


def test_edited_pin_box_or_slots(monkeypatch):
    moved = [dict(PIN[0], y1=96.0), PIN[1]]                     # 钉子框改了 6px
    e = _eng(monkeypatch, {(50, 8): moved}, [_col(8)])
    assert Engine._unapplied_pins(e, _step(), 50) == [8]
    near = [dict(PIN[0], y1=91.5), PIN[1]]                      # ≤3px 当同一条（同 remap 旗阈值）
    e = _eng(monkeypatch, {(50, 8): near}, [_col(8)])
    assert Engine._unapplied_pins(e, _step(), 50) == []
    e = _eng(monkeypatch, {(50, 8): PIN[:1]}, [_col(8)])        # 格号集合变了
    assert Engine._unapplied_pins(e, _step(), 50) == [8]


def test_remapped_col_compares_slots_only(monkeypatch):
    shifted = [dict(c, y0=c["y0"] + 40, y1=c["y1"] + 40) for c in PIN]
    e = _eng(monkeypatch, {(50, 8): PIN}, [_col(8, flags=("manual_cells", "manual_cells_remapped"), cells=shifted)])
    assert Engine._unapplied_pins(e, _step(), 50) == []


def test_retired_pin_flagged_col_is_stale(monkeypatch):
    e = _eng(monkeypatch, {(50, 8): PIN}, [_col(8), _col(3)])   # 第 3 列的钉子已撤，产物还带旗
    assert Engine._unapplied_pins(e, _step(), 50) == [3]

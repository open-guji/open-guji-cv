"""钉子不进指纹，已跑过的页再加钉子要判过期（engine._unapplied_pins）：只看 row_segment 本页有钉子而产物该列没带 manual_cells 旗。"""
from types import SimpleNamespace

from open_guji_cv.core.engine import Engine


def _eng(monkeypatch, pins, raw, gate=None):
    monkeypatch.setattr("open_guji_cv.feedback.lookup.resolved_manual_cells", lambda book: pins)
    e = SimpleNamespace(book=SimpleNamespace(id="b"), _pcache={},
                        store=SimpleNamespace(read_raw=lambda b, s, k: (gate if s == "column_geometry" else raw)))
    return e


def _step(sid="row_segment"):
    return SimpleNamespace(spec=SimpleNamespace(id=sid))


def test_new_pin_on_already_pinned_page(monkeypatch):
    raw = {"cells": {"columns": [{"col": 8, "flags": ["manual_cells"]}, {"col": 1, "flags": []}]}}
    e = _eng(monkeypatch, {(50, 8): [1], (50, 1): [1]}, raw)
    assert Engine._unapplied_pins(e, _step(), 50) == [1]       # 1 列钉子没用上


def test_all_pins_applied_or_no_pins_unchanged(monkeypatch):
    raw = {"cells": {"columns": [{"col": 8, "flags": ["manual_cells"]}]}}
    e = _eng(monkeypatch, {(50, 8): [1]}, raw)
    assert Engine._unapplied_pins(e, _step(), 50) == []
    assert Engine._unapplied_pins(e, _step(), 51) == []        # 本页没有钉子：不读产物


def test_other_steps_ignored(monkeypatch):
    e = _eng(monkeypatch, {(50, 1): [1]}, {})
    assert Engine._unapplied_pins(e, _step("cell_shrink"), 50) == []


def test_pin_col_outside_gate_not_counted(monkeypatch):
    raw = {"cells": {"columns": [{"col": 8, "flags": ["manual_cells"]}, {"col": 1, "flags": []}]}}
    gate = {"column_geometry": {"columns": [{"col": 8}]}}      # 闸里没有第 1 列：钉子套不上、永不打旗
    e = _eng(monkeypatch, {(50, 8): [1], (50, 1): [1]}, raw, gate)
    assert Engine._unapplied_pins(e, _step(), 50) == []

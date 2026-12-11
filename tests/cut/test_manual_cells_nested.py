# -*- coding: utf-8 -*-
"""人钉整列里的嵌套小注（两字母子列 ba／bb，doc/design/夹注嵌套小注坐标.md）：格式检查、缝、读序。"""
from __future__ import annotations

import json
from types import SimpleNamespace

from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.steps.row_segment import _apply_manual_cells

# 脉经 2:17:1 的样子（格号示意）：正文 4；外层夹注 5–9，右行 a，左行 5b 沙、嵌套 6–8（一作涉｜又作妙）、9b 達；正文 10
_X = {"a": (60, 100), "b": (0, 40), "ba": (20, 40), "bb": (0, 20), "": (0, 100)}


def _cell(slot, sub, kind=None):
    x0, x1 = _X[sub]
    y0 = slot * 40
    return {"slot": slot, "sub": sub or None, "kind": kind or ({"": "char"}.get(sub) or ("jiazhu_" + sub[-1])),
            "y0": y0, "y1": y0 + 38, "x0": x0, "x1": x1}


def _spec():
    return ([_cell(4, "")] + [_cell(s, "a") for s in range(5, 10)] + [_cell(5, "b")]
            + [_cell(s, "ba") for s in (6, 7, 8)] + [_cell(s, "bb") for s in (6, 7, 8)]
            + [_cell(9, "b"), _cell(10, "")])


def _check(tmp_path, cells):
    from open_guji_cv.feedback.lookup import check_manual_cells
    item = {"id": "b:17:1", "shard": "char-segmentation/manual-cells", "status": "active",
            "anchor": {"book": "b", "page": 17, "col": 1}, "expected": {"cells": cells}}
    p = tmp_path / "items.jsonl"
    p.write_text(json.dumps(item, ensure_ascii=False) + "\n", encoding="utf-8")
    return check_manual_cells(p)


def test_check_accepts_nested_in_reading_order(tmp_path):
    assert _check(tmp_path, _spec()) == []


def test_check_rejects_nested_field_bad_sub_kind_and_order(tmp_path):
    cells = _spec()
    cells[7]["nested"] = "a"
    assert any("nested" in s for s in _check(tmp_path, cells))
    cells = _spec()
    cells[7]["sub"] = "bab"
    assert any("0–2 个" in s for s in _check(tmp_path, cells))
    cells = _spec()
    cells[7]["kind"] = "jiazhu_b"           # 6ba 该是 jiazhu_a
    assert any("kind=jiazhu_a" in s for s in _check(tmp_path, cells))
    cells = _spec()
    cells[7], cells[10] = cells[10], cells[7]   # 6ba 与 6bb 换位
    assert any("按读序排" in s for s in _check(tmp_path, cells))


def test_apply_manual_cells_gap_per_parent():
    gate = SimpleNamespace(period=40.0, ref_w=100.0, columns=[
        SimpleNamespace(col=1, content_x=(0.0, 100.0), border_top=0.0, border_bottom=500.0)])
    wins = SimpleNamespace(page_size=(1000, 1000), column=lambda col: None)
    pc = PageCells(page=17, period=40.0, ref_w=100.0, columns=[ColumnCells(col=1, ok=True, n_body_slots=1, cells=[
        CellRec(slot=1, pos=1, y0=0, y1=10, x0=0, x1=10, kind="char", order=0)])])
    out = _apply_manual_cells(pc, {1: _spec()}, gate, wins).columns[0]
    gap = {(c.slot, c.sub): c.gap_center for c in out.cells}
    assert gap[(5, "a")] == gap[(5, "b")] == 50.0          # 外层：a 的 x0 60 与 b 的 x1 40 之间
    assert gap[(6, "ba")] == gap[(8, "bb")] == 20.0        # 嵌套：ba 的 x0 20 与 bb 的 x1 20
    assert gap[(4, None)] is None
    assert [c.order for c in out.cells] == list(range(len(out.cells)))
    assert out.n_body_slots == 7                           # 4–10 七个格号


def test_extractor_and_wenyi_reading_order():
    from open_guji_cv.clustering.extractor import CharInstance, jiazhu_reading_order
    from open_guji_cv.feedback.wenyi import reading_order
    spec = _spec()
    chars = {(4, ""): "正", (5, "b"): "沙", (6, "ba"): "一", (7, "ba"): "作", (8, "ba"): "涉",
             (6, "bb"): "又", (7, "bb"): "作", (8, "bb"): "妙", (9, "b"): "達", (10, ""): "文"}
    want = "正" + "右" * 5 + "沙一作涉又作妙達文"
    insts = [CharInstance(id=chars.get((c["slot"], c["sub"] or ""), "右"), book="b", page="17", col=1, idx=c["slot"] - 1,
                          bbox=(0, 0, 1, 1), cell_type="char", ocr_text=None, ocr_confidence=0.0, patch_path="",
                          ink_ratio=0.1, height=1.0, width=1.0, flags=[], sub=c["sub"]) for c in reversed(spec)]
    assert "".join(r.id for r in jiazhu_reading_order(insts)) == want
    col = {"col": 1, "chars": [{"id": f"b:17:1:{c['slot']}{c['sub'] or ''}", "slot": c["slot"], "sub": c["sub"],
                                "char": chars.get((c["slot"], c["sub"] or ""), "右")} for c in spec]}
    assert "".join(ch for _, ch in reading_order([col])) == want

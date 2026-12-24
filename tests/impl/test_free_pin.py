"""free 版式按列钉字界：格式检查、钉子 → 字框、marks 转钉子（两路一致）、缺省不进 params dump。"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

from open_guji_cv.impl.free.free_pin import build, check_free_cells

CELLS = [
    {"slot": 1, "sub": None, "kind": "char", "y0": 100, "y1": 180},
    {"slot": 2, "sub": "a", "kind": "jiazhu_a", "y0": 180, "y1": 220},
    {"slot": 3, "sub": "a", "kind": "jiazhu_a", "y0": 220, "y1": 262},
    {"slot": 2, "sub": "b", "kind": "jiazhu_b", "y0": 182, "y1": 240},
    {"slot": 4, "sub": None, "kind": "jiazhu_solo", "y0": 262, "y1": 300},
]


def _lr(ya, yb):
    return 40, 140            # 左右缝：x 40…140（宽 100，中点 90）


def test_build_splits_note_lanes_at_the_seam_and_pairs_lanes_by_row_overlap():
    out = build(CELLS, _lr)
    assert [(c["kind"], c["zone"]) for c in out] == [
        ("char", 1), ("jiazhu_a", 2), ("jiazhu_a", 3), ("jiazhu_b", 2), ("jiazhu_solo", 4)]       # a 整行先、b 后；行重叠的 a、b 一个区（一区一对＝按行配）
    a = next(c for c in out if c["kind"] == "jiazhu_a")
    b = next(c for c in out if c["kind"] == "jiazhu_b")
    ch = out[0]
    assert (a["x0"], a["x1"]) == (90, 140) and (b["x0"], b["x1"]) == (40, 90) and (ch["x0"], ch["x1"]) == (40, 140)


def test_check_free_cells_reports_bad_pins():
    assert check_free_cells(CELLS) == []
    assert check_free_cells([]) == ["cells 为空"]
    bad = [{"slot": 1, "kind": "jiazhu_a", "sub": None, "y0": 5, "y1": 5}, {"slot": 1, "kind": "x", "sub": None, "y0": 1, "y1": 2}]
    msg = "；".join(check_free_cells(bad))
    assert "y0<y1" in msg and "sub 应为 'a'" in msg and "kind='x'" in msg


def test_resolved_free_pins_only_reads_free_items(tmp_path, monkeypatch):
    from open_guji_cv.feedback import free_pins, lookup
    from open_guji_cv.gold.item import GoldItem
    from open_guji_cv.gold.store import verdict_store
    monkeypatch.setenv("GUJI_VERDICTS_DIR", str(tmp_path))
    mk = lambda i, exp: GoldItem.model_validate({"id": i, "anchor": {"book": "b1", "page": int(i.split(':')[1]), "col": 2},
                                                 "expected": exp, "label_origin": "consensus"})
    verdict_store().upsert(lookup.MANUAL_CELLS_SHARD, [
        mk("b1:5:2", {"layout": "free", "cells": CELLS}),
        mk("b1:6:2", {"cells": [{"slot": 1, "kind": "char", "x0": 0, "x1": 9, "y0": 1, "y1": 5}]}),     # row_segment 钉：不归 free
        mk("b1:7:2", {"layout": "free", "cells": [{"slot": 1, "kind": "char", "sub": None, "y0": 9, "y1": 3}]})])   # 坏格式：不生效
    pins = free_pins.resolved_free_pins("b1")
    assert list(pins) == [(5, 2)] and pins[(5, 2)] == CELLS
    assert (6, 2) in lookup.resolved_manual_cells("b1")


def test_grid_chain_skips_free_pins_and_says_so(tmp_path, monkeypatch, capsys):
    """格网链（row_segment／回填 geom／推钉预检）不读 layout=free 的钉（页面坐标，x 占位 0/1；字貫 vol01 8:1:12 反框），跳过几条要报。"""
    from open_guji_cv.feedback import free_pins, lookup, pins_check
    from open_guji_cv.gold.item import GoldItem
    from open_guji_cv.gold.store import verdict_store
    monkeypatch.setenv("GUJI_VERDICTS_DIR", str(tmp_path))
    lookup._FREE_PINS_SAID.clear()
    mk = lambda i, exp: GoldItem.model_validate({"id": i, "anchor": {"book": "b2", "page": int(i.split(':')[1]), "col": 2},
                                                 "expected": exp, "label_origin": "consensus"})
    free = mk("b2:5:2", {"layout": "free", "cells": CELLS})
    grid = mk("b2:6:2", {"cells": [{"slot": 1, "kind": "char", "x0": 0, "x1": 9, "y0": 1, "y1": 5}]})
    verdict_store().upsert(lookup.MANUAL_CELLS_SHARD, [free, grid])
    assert list(lookup.resolved_manual_cells("b2")) == [(6, 2)]
    assert "跳过 1 条 layout=free" in capsys.readouterr().err
    lookup.resolved_manual_cells("b2")
    assert "跳过" not in capsys.readouterr().err                       # 同册同条数只报一次
    assert list(pins_check.pins_of([free, grid], "b2")) == [(6, 2)]
    spec = importlib.util.spec_from_file_location("pins_geom_backfill", Path(__file__).resolve().parents[2] / "scripts" / "pins_geom_backfill.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert [r["id"] for r in m.no_geom_items([free.model_dump(), grid.model_dump()])] == ["b2:6:2"]
    free_pins.resolved_free_pins("b2")
    assert "跳过 1 条没标 layout=free" in capsys.readouterr().err       # 反向：free 链不吃格网钉，也报


def test_cell_cut_col_pins_only_in_dump_when_on():
    from open_guji_cv.steps.cell_cut import CellCutParams
    assert "col_pins" not in CellCutParams().model_dump()
    assert CellCutParams(col_pins=True).model_dump()["col_pins"] is True


def _script():
    f = Path(__file__).resolve().parents[2] / "scripts" / "marks_to_free_pins.py"
    spec = importlib.util.spec_from_file_location("marks_to_free_pins", f)
    m = importlib.util.module_from_spec(spec)
    sys.modules["marks_to_free_pins"] = m
    spec.loader.exec_module(m)
    return m


MARK = {"segments": [{"type": "char", "n": 2, "bounds": [0, 100, 200]},
                     {"type": "jiazhu", "a": {"n": 3, "bounds": [200, 240, 280, 320]}, "b": {"n": 2, "bounds": [200, 255, 320]}},
                     {"type": "solo", "n": 1, "bounds": [320, 360]}]}


def test_marks_to_cells_pair_jiazhu_by_slot_and_keep_uneven_lanes():
    s = _script()
    cells = s.to_cells(MARK)
    assert [(c["slot"], c["sub"], c["kind"]) for c in cells] == [
        (1, None, "char"), (2, None, "char"), (3, "a", "jiazhu_a"), (4, "a", "jiazhu_a"), (5, "a", "jiazhu_a"),
        (3, "b", "jiazhu_b"), (4, "b", "jiazhu_b"), (6, None, "jiazhu_solo")]
    assert check_free_cells(cells) == []


def test_two_routes_must_agree_before_a_pin_is_made():
    s = _script()
    near = json.loads(json.dumps(MARK))
    near["segments"][1]["a"]["bounds"] = [201, 242, 281, 320]
    merged, note = s.merge(MARK, near, 0.3)
    assert merged is not None and merged["segments"][1]["a"]["bounds"][1] == 241.0
    far = json.loads(json.dumps(MARK))
    far["segments"][1]["b"]["bounds"] = [200, 290, 320]
    assert s.merge(MARK, far, 0.3)[0] is None
    other = json.loads(json.dumps(MARK))
    other["segments"][1]["b"] = {"n": 3, "bounds": [200, 240, 280, 320]}
    assert s.merge(MARK, other, 0.3)[1] == "段型或每行字数不同"


def test_blank_gap_tolerance_matches_the_pilot_convention():
    """行内留白（相邻格跨度 > 1.5 格距）那一界两路贴上贴下不同，不计偏差；严格模式照旧算。"""
    s = _script()
    a = {"segments": [{"type": "char", "n": 3, "bounds": [0, 100, 350, 400]}]}   # 中间格 250 高＝留白
    b = {"segments": [{"type": "char", "n": 3, "bounds": [0, 180, 350, 400]}]}   # 100 号界贴到 180
    assert s.merge(a, b, 0.4)[0] is not None
    assert s.merge(a, b, 0.4, gap=False)[0] is None


def test_uneven_lanes_pair_by_row_not_by_index():
    """a 22 字、b 24 字，b 前面多两个字：按序号配会错位两格，按行重叠配 a[0] 配 b[2]。"""
    cells = []
    for i in range(24):
        cells.append({"slot": i + 1, "sub": "b", "kind": "jiazhu_b", "y0": 100 + 100 * i, "y1": 200 + 100 * i})
    for i in range(22):
        cells.append({"slot": i + 1, "sub": "a", "kind": "jiazhu_a", "y0": 300 + 100 * i, "y1": 400 + 100 * i})
    out = build(cells, _lr)
    z = {}
    for c in out:
        z.setdefault(c["zone"], []).append((c["kind"], c["y0"]))
    pairs = [v for v in z.values() if len(v) == 2]
    assert len(pairs) == 22 and all(v[0][1] == v[1][1] for v in pairs) and len(z) == 24


def test_marks_cells_pass_the_generic_manual_cells_check(tmp_path):
    """转换出的钉子格带占位 x0／x1，过 lookup.check_manual_cells 的通用格式检查（manager 的钉子体检不报 free 钉）。"""
    from open_guji_cv.feedback import lookup
    s = _script()
    it = s.item("b1", "5:2", s.to_cells(MARK), "consensus", "t")
    f = tmp_path / "items.jsonl"
    it["history"][0]["ts"] = "2026-12-22T00:00:00Z"
    f.write_text(json.dumps(it, ensure_ascii=False) + "\n", encoding="utf-8")
    assert lookup.check_manual_cells(f) == []


def test_page_pins_token_follows_pin_edits_and_only_touches_pinned_pages(tmp_path, monkeypatch):
    """钉子增、改、删，涉及页的指纹摘要跟着变（cell_cut 因此过期重切），没钉的页永远 None；col_pins 关着引擎不加键。"""
    from open_guji_cv.core.engine import _page_tokens
    from open_guji_cv.core.step import STEPS
    from open_guji_cv.core import free_pins_token as free_pins
    from open_guji_cv.feedback import lookup
    from open_guji_cv.gold.item import GoldItem
    from open_guji_cv.gold.store import verdict_store
    from open_guji_cv.steps.cell_cut import CellCutParams
    monkeypatch.setenv("GUJI_VERDICTS_DIR", str(tmp_path))
    free_pins._CACHE.clear()

    def put(page, cells):
        verdict_store().upsert(lookup.MANUAL_CELLS_SHARD, [GoldItem.model_validate(
            {"id": f"b1:{page}:2", "anchor": {"book": "b1", "page": page, "col": 2},
             "expected": {"layout": "free", "cells": cells}, "label_origin": "consensus"})], why="t")
    assert free_pins.page_pins_token("b1", 5) is None
    put(5, CELLS)
    t1 = free_pins.page_pins_token("b1", 5)
    assert t1 and free_pins.page_pins_token("b1", 6) is None
    moved = [dict(c, y1=c["y1"] + 3) if c["slot"] == 1 else c for c in CELLS]
    put(5, moved)
    t2 = free_pins.page_pins_token("b1", 5)
    assert t2 and t2 != t1                                    # 改一个界：摘要变
    put(6, CELLS)
    assert free_pins.page_pins_token("b1", 5) == t2           # 别页加钉：本页摘要不变
    book = type("B", (), {"id": "b1"})()
    st = STEPS["cell_cut"]
    assert _page_tokens(st, book, 5, CellCutParams(col_pins=True))["free_pins"] == t2
    assert "free_pins" not in _page_tokens(st, book, 5, CellCutParams())     # 开关关着：指纹逐位不变
    assert "free_pins" not in _page_tokens(st, book, 7, CellCutParams(col_pins=True))   # 没钉的页不变


def test_free_pins_token_shard_matches_lookup():
    from open_guji_cv.core import free_pins_token
    from open_guji_cv.feedback import lookup
    assert free_pins_token.SHARD == lookup.MANUAL_CELLS_SHARD

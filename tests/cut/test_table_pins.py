"""表格格的人裁钉：写成事件、读回、绑格、落到切字结果；没钉的格不动，钉了重跑一样。"""
from __future__ import annotations

from open_guji_cv.feedback.events import EventLog
from open_guji_cv.feedback.table_pins import load_pins, pin_event
from open_guji_cv.impl.table.table_chars import table_page_chars
from tests.cut.test_table_chars import _two_cell_page



def _write(tmp_path, monkeypatch, lines, box, at=(1, 1, 1), batch="TP-t-1", seq=1, by="tester"):
    monkeypatch.setenv("GUJI_FEEDBACK_DIR", str(tmp_path / "fb"))
    ev = pin_event(batch, seq, "tbook", 7, *at, box, lines, by)
    EventLog().append([ev])
    return ev


def _lines():
    return [{"kind": "blank", "chars": []},
            {"kind": "mixed", "chars": [["甲", [400, 150, 450, 200]], ["乙", [400, 210, 450, 260], "note"]]},
            {"kind": "note", "dir": "h", "chars": [["丙", [500, 300, 540, 340], "note"]]}]


def test_pin_roundtrip_and_apply(tmp_path, monkeypatch):
    g, grid = _two_cell_page()
    cell_box = _quad_box(grid)
    ev = _write(tmp_path, monkeypatch, _lines(), box=cell_box)
    pins = load_pins("tbook", 7)
    assert list(pins) == [(1, 1, 1)] and pins[1, 1, 1].event == ev.id and pins[1, 1, 1].n_chars == 3
    base, _, _ = table_page_chars("tbook", 7, g, grid)
    pc, patches, cut = table_page_chars("tbook", 7, g, grid, pins=pins)
    first = next(c for c in cut.cells if (c.tab, c.row, c.tier) == (1, 1, 1))
    assert first.pin == ev.id and [c.order for c in first.chars] == [1, 2, 3]
    assert [(ln["line"], ln["kind"], ln["n"]) for ln in first.lines] == [(1, "blank", 0), (2, "mixed", 2), (3, "note", 1)]
    assert first.lines[1]["note_from"] == 2 and first.lines[2]["dir"] == "h"
    assert [c.note for c in first.chars] == [False, True, True]
    assert [(c.col, c.seq) for c in first.chars] == [(2, 1), (2, 2), (3, 1)]
    got = [r for c in pc.columns for r in c.chars if "table_pin" in r.flags]
    assert len(got) == 3 and all(r.patch_key in patches for r in got)
    other = [c for c in pc.columns if not any("table_pin" in r.flags for r in c.chars)]
    assert [c.col for c in other] == [c.col for c in base.columns[1:]]          # 没钉的格逐位不变
    again, _, _ = table_page_chars("tbook", 7, g, grid, pins=pins)
    assert again.model_dump() == pc.model_dump()                                # 重跑一样


def test_pin_off_cell_not_adopted(tmp_path, monkeypatch):
    g, grid = _two_cell_page()
    _write(tmp_path, monkeypatch, _lines(), box=(0.0, 0.0, 100.0, 100.0))       # 格框对不上
    pc, _, cut = table_page_chars("tbook", 7, g, grid, pins=load_pins("tbook", 7))
    assert [u["why"] for u in cut.unbound] == ["box_moved"]
    assert not any("table_pin" in r.flags for c in pc.columns for r in c.chars)


def test_latest_wins_void_and_level(tmp_path, monkeypatch):
    g, grid = _two_cell_page()
    box = _quad_box(grid)
    _write(tmp_path, monkeypatch, _lines(), box=box, seq=1)
    ev2 = pin_event("TP-t-1", 2, "tbook", 7, 1, 1, 1, box, [{"kind": "main", "chars": [["丁", [400, 150, 450, 200]]]}], "tester", ts="2999-01-01T00:00:00Z")
    EventLog().append([ev2])
    assert load_pins("tbook", 7)[1, 1, 1].n_chars == 1
    void = pin_event("TP-t-1", 3, "tbook", 7, 1, 1, 1, box, [], "tester", ts="2999-01-02T00:00:00Z")
    void.payload["void"] = True
    EventLog().append([void])
    assert load_pins("tbook", 7) == {}
    ai = pin_event("TP-t-2", 1, "tbook", 7, 1, 1, 1, box, _lines(), "claude-x")
    ai.payload["level"] = "ai"
    EventLog().append([ai])
    assert load_pins("tbook", 7) == {}                                           # 只认人裁


def _quad_box(grid):
    qs = [q for st in grid["strips"] for c in st["cells"][:1] for q in c["quad"]]
    return (min(q[0] for q in qs), min(q[1] for q in qs), max(q[0] for q in qs), max(q[1] for q in qs))


def test_pinned_cell_order_and_reads(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from open_guji_cv.core.table_cols import table_col_id
    from open_guji_cv.steps.table_order import _pinned_cell
    g, grid = _two_cell_page()
    _write(tmp_path, monkeypatch, _lines(), box=_quad_box(grid))
    pin = load_pins("tbook", 7)[1, 1, 1]
    cells, reads = _pinned_cell("tbook", 7, 1, SimpleNamespace(at=[1, 1]), pin)
    assert [ln.ids for ln in cells[0].lines] == [[f"tbook:7:{table_col_id(1, 1, 1, 2)}:1", f"tbook:7:{table_col_id(1, 1, 1, 2)}:2"],
                                                 [f"tbook:7:{table_col_id(1, 1, 1, 3)}:1"]]
    assert [ln.note for ln in cells[0].lines] == [2, 1] and cells[0].lines[1].dir == "h"
    assert [(r.char, r.pin, r.gap, r.same) for r in reads] == [("甲", True, 9.0, True), ("乙", True, 9.0, True), ("丙", True, 9.0, True)]
    assert reads[0].model_dump()["pin"] is True


def test_layout_carries_pin_and_unbound(tmp_path, monkeypatch):
    from tests.cut.test_table_chars_step import _ctx_with_table
    from open_guji_cv.core.step import STEPS
    monkeypatch.setenv("GUJI_FEEDBACK_DIR", str(tmp_path / "fb"))
    _, grid = _two_cell_page()
    EventLog().append([pin_event("TP-t-1", 1, "tb", 1, 1, 1, 1, _quad_box(grid), _lines(), "tester"),
                       pin_event("TP-t-1", 2, "tb", 1, 1, 1, 2, (0.0, 0.0, 9.0, 9.0), _lines(), "tester")])
    ctx, _ = _ctx_with_table(tmp_path)
    lay = STEPS["table_chars"].run_page(ctx, 1)["table_layout"]
    assert [(c.at, bool(c.pin)) for c in lay.tables[0].cells] == [([1, 1], True), ([1, 2], False)]
    assert [(u["at"], u["why"]) for u in lay.unbound_pins] == [([1, 1, 2], "box_moved")]
    assert "pin" not in lay.tables[0].cells[1].model_dump()

"""整列钉子按写入时的列图几何底换算到现行列图（CV0 11-26 批的钉子护栏）。"""
from types import SimpleNamespace as NS

from open_guji_cv.products.kinds.borders import VLineRec
from open_guji_cv.steps import row_segment as rs
from open_guji_cv.steps._warpmap import ColumnMapper

PW = 2000


def _wrec(left, right, top=100.0, bottom=1900.0):
    return NS(left_line=VLineRec(**left), right_line=VLineRec(**right), top_y=top, bottom_y=bottom, ruled=False)


def _wins(wrec):
    return NS(page_size=(PW, 2400), column=lambda c: wrec if c == 3 else None)


STRAIGHT = ({"x_at_top": 900.0, "slope": 0.002}, {"x_at_top": 1100.0, "slope": 0.002})
#: 同斜率三段（outer_bar 让整页成三段时内侧列的样子）：几何上同一条线，列图按三带矫正
BENT = ({"x_at_top": 900.0, "slope": 0.002, "k2": 0.002, "k3": 0.002, "y1": 500.0, "y2": 1500.0},
        {"x_at_top": 1100.0, "slope": 0.002, "k2": 0.002, "k3": 0.002, "y1": 500.0, "y2": 1500.0})
SPEC = [{"slot": 1, "kind": "char", "x0": 20.0, "x1": 180.0, "y0": 300.0, "y1": 460.0},
        {"slot": 2, "kind": "char", "x0": 20.0, "x1": 180.0, "y0": 1300.0, "y1": 1460.0}]


def _geom(wrec):
    return {"v": 1, **rs._geom_of(wrec, PW)}


def test_same_geom_untouched():
    w = _wrec(*STRAIGHT)
    out, flagged = rs._remap_manual({3: SPEC}, {3: _geom(w)}, _wins(w), 7)
    assert out[3] is SPEC and not flagged


def test_no_geom_untouched(capsys):
    w = _wrec(*BENT)
    out, flagged = rs._remap_manual({3: SPEC}, {}, _wins(w), 7)
    assert out[3] is SPEC and not flagged
    assert "没记列图几何底" in capsys.readouterr().err


def test_remap_lands_on_same_page_pixels():
    old_w, new_w = _wrec(*STRAIGHT, top=60.0), _wrec(*BENT)
    out, flagged = rs._remap_manual({3: SPEC}, {3: _geom(old_w)}, _wins(new_w), 7)
    assert flagged == {3}                                   # 上界挪了 40px，送人核
    old_m, new_m = ColumnMapper.of(PW, old_w), ColumnMapper.of(PW, new_w)
    for a, b in zip(SPEC, out[3]):
        for (x, y), (nx, ny) in (((a["x0"], a["y0"]), (b["x0"], b["y0"])), ((a["x1"], a["y1"]), (b["x1"], b["y1"]))):
            px, py = old_m.to_page_tl(x, y)
            qx, qy = new_m.to_page_tl(nx, ny)
            assert abs(px - qx) < 1.5 and abs(py - qy) < 1.5


def test_small_shift_not_flagged():
    old_w = _wrec(*STRAIGHT, top=101.0)
    out, flagged = rs._remap_manual({3: SPEC}, {3: _geom(old_w)}, _wins(_wrec(*STRAIGHT)), 7)
    assert not flagged and abs(out[3][0]["y0"] - (SPEC[0]["y0"] + 1.0)) < 0.2


def test_page_manual_geom_reads_basis(tmp_path, monkeypatch):
    import json
    from open_guji_cv.gold import store as gs
    d = tmp_path / "char-segmentation" / "manual-cells"
    d.mkdir(parents=True)
    g = {"v": 1, "page_w": PW, "left": [1, 0, None, None, None, None]}
    rows = [{"id": "b1:7:3", "anchor": {"book": "b1", "page": 7, "col": 3}, "status": "active", "label_origin": "human",
             "expected": {"cells": SPEC}, "input": {"column_basis": {"col_sha": "x", "geom": g}},
             "history": [{"ts": "2026-11-26T00:00:00Z", "change": "created", "why": "t"}]},
            {"id": "b1:7:4", "anchor": {"book": "b1", "page": 7, "col": 4}, "status": "active", "label_origin": "human",
             "expected": {"cells": SPEC}, "input": {},
             "history": [{"ts": "2026-11-26T00:00:00Z", "change": "created", "why": "t"}]}]
    (d / "items.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setattr(gs, "verdict_store", lambda: gs.GoldStore(tmp_path))
    assert rs._page_manual_geom("b1", 7) == {3: g}
    assert rs._page_manual_geom("b1", 8) == {}


def test_no_geom_refused():
    """整列钉没记几何底：refuse 拒切并列出 书:页:列（史記 p2 老钉漂 6–35px，2026-12-06）；allow 照旧套。"""
    import pytest
    w = _wrec(*BENT)
    with pytest.raises(rs.ManualPinNoGeom) as e:
        rs._remap_manual({3: SPEC}, {}, _wins(w), 7, nogeom="refuse", book="19")
    assert "19:7:3" in str(e.value)
    out, flagged = rs._remap_manual({3: SPEC}, {}, _wins(w), 7, nogeom="allow", book="19")
    assert out[3] is SPEC and not flagged


def test_refuse_only_lists_pins_without_geom():
    import pytest
    w = _wrec(*STRAIGHT)
    wins = NS(page_size=(PW, 2400), column=lambda c: w)
    with pytest.raises(rs.ManualPinNoGeom) as e:
        rs._remap_manual({3: SPEC, 4: SPEC}, {3: _geom(w)}, wins, 7, nogeom="refuse", book="19")
    assert "19:7:4" in str(e.value) and "19:7:3" not in str(e.value)


def test_manual_nogeom_param_default_not_in_dump():
    p = rs.RowSegmentParams()
    assert p.manual_nogeom == "refuse" and "manual_nogeom" not in p.model_dump()


def test_shifted_column_raises_off_window():
    """列线改了、列号错位：旧第 3 列的钉子换到现行第 3 列（实为旁边一列）落在列图外，拒切（汉书 01 p61，cv 0.10.36）。"""
    import pytest
    old_w = _wrec(*STRAIGHT)
    new_w = _wrec({"x_at_top": 1100.0, "slope": 0.002}, {"x_at_top": 1300.0, "slope": 0.002})
    with pytest.raises(rs.ManualPinOffWindow) as e:
        rs._remap_manual({3: SPEC}, {3: _geom(old_w)}, _wins(new_w), 7, book="01")
    assert "01:7:3" in str(e.value)


def test_cell_shrink_inverted_box_raises():
    import pytest
    from open_guji_cv.steps.cell_shrink import _check_box_order
    _check_box_order((1.0, 2.0, 3.0, 4.0), "b:1:1:1")
    with pytest.raises(ValueError, match="反框"):
        _check_box_order((200.0, 271.0, 195.0, 400.0), "01:61:2:1")


def test_repaged_page_width_refused():
    """页图重裁（页宽变了）：钉子的页坐标换不到现行页图，换算会平移约一列宽又落回同号窗（汉书 23 p6、13 p33 漏拦）→ 拒切。"""
    import pytest
    w = _wrec(*STRAIGHT)
    g = _geom(w)
    g["page_w"] = PW + 196
    with pytest.raises(rs.ManualPinRepaged) as e:
        rs._remap_manual({3: SPEC}, {3: g}, _wins(w), 6, repage="refuse", book="23")
    assert "23:6:3" in str(e.value) and "页宽" in str(e.value)
    with pytest.raises(rs.ManualPinOffWindow) as e2:                                     # allow＝旧行为（这个合成例恰好落窗外）
        rs._remap_manual({3: SPEC}, {3: g}, _wins(w), 6, repage="allow", book="23")
    assert type(e2.value) is rs.ManualPinOffWindow
    out, fl = rs._remap_manual({3: SPEC}, {3: _geom(w)}, _wins(w), 6, repage="refuse", book="23")
    assert out[3] is SPEC and not fl                                             # 几何一致照旧原样


def test_window_shift_over_half_column_refused_same_width():
    """页宽没变、同号列窗在页坐标里挪了超半列（但换算后中心仍在列图内）也拒切；小位移照旧换算。"""
    import pytest
    old_w = _wrec({"x_at_top": 1000.0, "slope": 0.002}, {"x_at_top": 1200.0, "slope": 0.002})
    far = _wrec({"x_at_top": 1130.0, "slope": 0.002}, {"x_at_top": 1330.0, "slope": 0.002})
    near = _wrec({"x_at_top": 1030.0, "slope": 0.002}, {"x_at_top": 1230.0, "slope": 0.002})
    with pytest.raises(rs.ManualPinRepaged):
        rs._remap_manual({3: SPEC}, {3: _geom(old_w)}, _wins(far), 6, repage="refuse", book="23")
    out, fl = rs._remap_manual({3: SPEC}, {3: _geom(old_w)}, _wins(near), 6, repage="refuse", book="23")
    assert 3 in out


def test_manual_repage_param_default_not_in_dump():
    p = rs.RowSegmentParams()
    assert p.manual_repage == "refuse" and "manual_repage" not in p.model_dump()

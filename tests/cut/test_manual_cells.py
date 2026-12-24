"""人工指定整列格（row_segment 1.20，`lookup.resolved_manual_cells` → `_apply_manual_cells`）。"""
from types import SimpleNamespace

from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.steps.row_segment import _apply_manual_cells


def _col(n):
    return ColumnCells(col=n, ok=True, n_body_slots=3, cells=[
        CellRec(slot=1, pos=1, y0=0, y1=10, x0=0, x1=10, kind="char", order=0)])


def _env():
    gate = SimpleNamespace(period=100.0, ref_w=200.0, columns=[
        SimpleNamespace(col=n, content_x=(0.0, 100.0), border_top=0.0, border_bottom=500.0) for n in (1, 2)])
    wins = SimpleNamespace(page_size=(1000, 1000), column=lambda col: None)
    return gate, wins


def test_no_manual_is_identity():
    gate, wins = _env()
    pc = PageCells(page=5, period=100.0, ref_w=200.0, columns=[_col(1), _col(2)])
    assert _apply_manual_cells(pc, {}, gate, wins) is pc


def test_manual_replaces_only_named_column():
    gate, wins = _env()
    pc = PageCells(page=5, period=100.0, ref_w=200.0, columns=[_col(1), _col(2)])
    spec = [
        {"slot": 1, "sub": "a", "kind": "jiazhu_a", "y0": 0, "y1": 40, "x0": 60, "x1": 100},
        {"slot": 1, "sub": "b", "kind": "jiazhu_b", "y0": 10, "y1": 50, "x0": 0, "x1": 40},
        {"slot": 2, "sub": None, "kind": "char", "y0": 60, "y1": 120, "x0": 10, "x1": 90},
    ]
    out = _apply_manual_cells(pc, {2: spec}, gate, wins)
    assert out.columns[0] is pc.columns[0]
    c = out.columns[1]
    assert "roster" in c.flags and "manual_cells" in c.flags
    assert [(x.slot, x.sub) for x in c.cells] == [(1, "a"), (1, "b"), (2, None)]
    assert c.n_body_slots == 2 and c.boundaries == []
    assert c.cells[0].gap_center == 50.0 and c.cells[2].gap_center is None


def _grid_col():
    """满宽、上下相接的两个人工格框（0–100、100–200），每格中间一个字，邻字笔画伸进上下格。"""
    import numpy as np
    img = np.full((200, 80), 255, np.uint8)
    img[30:70, 20:60] = 0          # 格 1 的字
    img[130:170, 20:60] = 0        # 格 2 的字
    img[95:100, 30:50] = 0         # 格 2 的字头小块伸到格 1 底（框外 padding 会裹进来）
    cells = [CellRec(slot=1, pos=1, y0=0, y1=100, x0=0, x1=80, kind="char", order=0, flags=["manual"]),
             CellRec(slot=2, pos=2, y0=100, y1=200, x0=0, x1=80, kind="char", order=1, flags=["manual"])]
    cc = ColumnCells(col=3, ok=True, n_body_slots=2, cells=cells, boundaries=[],
                     flags=["roster", "manual_cells"])
    return img, cc


def test_manual_ink_fit_off_keeps_box_crop():
    from open_guji_cv.steps.cell_shrink import _roster_crops
    img, cc = _grid_col()
    (i1, _), (i2, _) = _roster_crops("b", 1, cc, img, 0.08)
    assert i2.bbox[1] < 100        # 旧行为：格 2 外扩进格 1
    assert i1.height == 100.0


def test_manual_ink_fit_shrinks_and_whitens_outside_box():
    from open_guji_cv.steps.cell_shrink import _roster_crops
    img, cc = _grid_col()
    (i1, p1), (i2, p2) = _roster_crops("b", 1, cc, img, 0.08, ink_fit=True)
    # 格 2：墨框 130–170 → 外扩 3.2 → 不越出格框上沿，裹不进格 1 的墨
    assert 100 <= i2.bbox[1] < 130 and i2.bbox[3] <= 200
    assert (i2.height, i2.width) == (40.0, 40.0)
    # 格 1：墨框含伸进来的小块（95–100），外扩到格框外的部分抹白
    x0, y0, x1, y1 = (int(v) for v in i1.bbox)
    assert y1 > 100
    assert (p1[100 - y0:, :] == 255).all()
    assert (p1 < 128).any()


def test_manual_ink_fit_default_on_off_not_in_hash():
    """2026-12-03 起缺省开；书层写 false＝关，普通 dump 留 false（重建参数不落回缺省开），算指纹时去键（＝改缺省前逐位相同）。"""
    from open_guji_cv.steps.cell_shrink import CellShrinkParams
    assert CellShrinkParams().manual_ink_fit is True
    assert CellShrinkParams().model_dump(mode="json")["manual_ink_fit"] is True
    off = CellShrinkParams(manual_ink_fit=False)
    assert off.model_dump(mode="json")["manual_ink_fit"] is False
    d = off.model_dump(mode="json", context={"hash": True})
    assert "manual_ink_fit" not in d and "manual_ink_fit_rev" not in d and "manual_ink_fit_foreign" not in d


def test_manual_ink_fit_keeps_own_stroke_crossing_box():
    """本格字的笔画大半在框内、伸出框一截（田左竖、正末横）：整块留下；邻字伸进来的大半在框外，照旧抹白。"""
    import numpy as np
    from open_guji_cv.steps.cell_shrink import _manual_fit_crop
    img = np.full((300, 80), 255, np.uint8)
    img[30:90, 20:60] = 0          # 本格字身，下沿伸出框（框到 80）
    img[92:96, 30:34] = 0          # 下格的小块，整块在框外
    img[70:110, 66:70] = 0         # 下格的长撇，大半在框外、伸进本框一截
    _, p, iw, ih = _manual_fit_crop(img, (0, 0, 80, 80), 0.0)
    assert ih == 60.0              # 墨框撑到字身下沿 90
    assert p.shape == (60, 50)     # 裁块 x 20–70、y 30–90
    assert (p[:, 0:40] < 128).all()
    assert (p[:, 46:50] < 128).sum() == 10 * 4     # 撇只留框内那截（y 70–80）


def test_manual_ink_fit_foreign_drops_neighbour_tail_inside_box():
    """manual_ink_fit_foreign：邻字伸进本框的那截（连通墨框内不到三成）也抹白、不撑墨框；相连两字（框内三成以上）不动。"""
    import numpy as np
    from open_guji_cv.steps.cell_shrink import CellShrinkParams, _manual_fit_crop
    img = np.full((300, 80), 255, np.uint8)
    img[30:70, 20:60] = 0          # 本格字身（框 0–80）
    img[70:110, 66:70] = 0         # 下格的长撇：框内 10 行、框外 30 行（框内 1/4）
    img[110:140, 40:70] = 0        # 撇连着下格字身
    _, p, iw, ih = _manual_fit_crop(img, (0, 0, 80, 80), 0.0)
    assert (p < 128).sum() > 40 * 40                      # 旧行为：撇那截留着、撑宽墨框
    _, p2, iw2, ih2 = _manual_fit_crop(img, (0, 0, 80, 80), 0.0, drop_foreign=True)
    assert (iw2, ih2) == (40.0, 40.0) and p2.shape == (40, 40) and (p2 < 128).all()
    img2 = np.full((300, 80), 255, np.uint8)
    img2[30:90, 20:60] = 0         # 本格字身下沿伸到 90，跟下格字连成一块（框内约一半）
    img2[90:150, 20:60] = 0
    _, p3, _, _ = _manual_fit_crop(img2, (0, 0, 80, 80), 0.0, drop_foreign=True)
    _, p4, _, _ = _manual_fit_crop(img2, (0, 0, 80, 80), 0.0)
    assert (p3 == p4).all()
    assert "manual_ink_fit_foreign" not in CellShrinkParams(manual_ink_fit=False, manual_ink_fit_foreign=True).model_dump(mode="json")
    assert "manual_ink_fit_foreign" not in CellShrinkParams(manual_ink_fit=True, manual_ink_fit_foreign=False).model_dump(mode="json", context={"hash": True})
    assert CellShrinkParams(manual_ink_fit=True, manual_ink_fit_foreign=True).model_dump(mode="json")["manual_ink_fit_foreign"] is True


def test_manual_ink_fit_rev_only_in_dump_when_on():
    from open_guji_cv.steps.cell_shrink import MANUAL_INK_FIT_REV, CellShrinkParams
    assert "manual_ink_fit_rev" not in CellShrinkParams(manual_ink_fit=False).model_dump(mode="json")
    assert CellShrinkParams(manual_ink_fit=True).model_dump(mode="json")["manual_ink_fit_rev"] == MANUAL_INK_FIT_REV


def test_manual_grid_n_counts_grid_slots_and_flags_overflow():
    """职名页开了 roster_grid_slots：人裁号是格网号（可跳号），n_body_slots 取格数与最大号的大者，超格数打旗。"""
    gate, wins = _env()
    pc = PageCells(page=5, period=100.0, ref_w=200.0, columns=[_col(1), _col(2)])
    gappy = [{"slot": s, "sub": None, "kind": "char", "y0": 10 * s, "y1": 10 * s + 8, "x0": 10, "x1": 90}
             for s in (3, 7, 21)]
    over = [{"slot": s, "sub": None, "kind": "char", "y0": 10 * s, "y1": 10 * s + 8, "x0": 10, "x1": 90}
            for s in (2, 28)]
    out = _apply_manual_cells(pc, {1: gappy, 2: over}, gate, wins, grid_n=21)
    a, b = out.columns
    assert a.n_body_slots == 21 and "roster_slot_overflow" not in a.flags
    assert b.n_body_slots == 28 and "roster_slot_overflow" in b.flags
    off = _apply_manual_cells(pc, {1: gappy}, gate, wins)
    assert off.columns[0].n_body_slots == 3 and "roster_slot_overflow" not in off.columns[0].flags


def test_manual_fit_crop_degenerate_box_does_not_crash():
    """退化框（宽或高为 0，人钉列号落到别的列位上时会出）：不进连通墨分支，照样要能回一个裁块，不报 UnboundLocalError。"""
    import numpy as np
    from open_guji_cv.steps.cell_shrink import _manual_fit_crop
    img = np.full((120, 80), 255, np.uint8)
    img[30:70, 20:60] = 0
    for drop in (False, True):
        for box in ((40, 10, 40, 60), (10, 50, 70, 50)):   # 零宽、零高
            (x0, y0, x1, y1), p, iw, ih = _manual_fit_crop(img, box, 0.1, drop_foreign=drop)
            assert x1 >= x0 and y1 >= y0
            assert not (p < 128).any()          # 没有框内，图块里不留墨


def test_manual_cells_recompute_ink_ratio():
    """钉后格框要重算 ink_ratio（此前一律 0.0）：上格半黑、下格全白。"""
    import numpy as np
    gate, wins = _env()
    img = np.full((200, 100), 255, np.uint8)
    img[0:50, :] = 0
    pc = PageCells(page=5, period=100.0, ref_w=200.0, columns=[_col(1), _col(2)])
    spec = [{"slot": 1, "kind": "char", "y0": 0, "y1": 100, "x0": 0, "x1": 100},
            {"slot": 2, "kind": "char", "y0": 100, "y1": 200, "x0": 0, "x1": 100}]
    out = _apply_manual_cells(pc, {2: spec}, gate, wins, img_of=lambda c: img)
    assert [c.ink_ratio for c in out.columns[1].cells] == [0.5, 0.0]
    base = _apply_manual_cells(pc, {2: spec}, gate, wins)      # 不给图＝旧行为
    assert [c.ink_ratio for c in base.columns[1].cells] == [0.0, 0.0]


def test_roster_blank_cell_is_empty_without_patch():
    """钉成 blank 的格不裁图块、记 empty（全唐文 040:86:9:1 版框被认成「卜」，GM2 12-03）；字格照旧 char。"""
    from open_guji_cv.steps.cell_shrink import _roster_crops
    img, cc = _grid_col()
    cc.cells[0].kind = "blank"
    (i1, p1), (i2, p2) = _roster_crops("b", 1, cc, img, 0.08)
    assert i1.cell_type == "empty" and p1 is None
    assert i2.cell_type == "char" and p2 is not None and p2.size > 0


def test_manual_cells_record_pin_sha():
    from open_guji_cv.steps.row_segment_pins import pin_sha
    gate, wins = _env()
    pc = PageCells(page=5, period=100.0, ref_w=200.0, columns=[_col(1), _col(2)])
    spec = [{"slot": 1, "kind": "char", "y0": 0, "y1": 100, "x0": 0, "x1": 100}]
    out = _apply_manual_cells(pc, {2: spec}, gate, wins)
    assert out.columns[1].pin_sha == pin_sha(spec) and out.columns[0].pin_sha is None
    assert "pin_sha" not in out.columns[0].model_dump(mode="json")                    # None 不落盘


def test_check_manual_cells_accepts_blank(tmp_path):
    """人工钉空位（kind=blank，manager #1671 换包认它）格式检查要放行。"""
    import json
    from open_guji_cv.feedback.lookup import check_manual_cells
    item = {"id": "b:5:1", "shard": "char-segmentation/manual-cells", "status": "active",
            "anchor": {"book": "b", "page": 5, "col": 1},
            "expected": {"cells": [
                {"slot": 1, "kind": "char", "y0": 0, "y1": 40, "x0": 0, "x1": 100},
                {"slot": 2, "kind": "blank", "y0": 40, "y1": 80, "x0": 0, "x1": 100}]}}
    p = tmp_path / "items.jsonl"
    p.write_text(json.dumps(item) + "\n", encoding="utf-8")
    assert check_manual_cells(p) == []
    item["expected"]["cells"][1]["kind"] = "nope"
    p.write_text(json.dumps(item) + "\n", encoding="utf-8")
    assert any("不认识" in s for s in check_manual_cells(p))


def test_check_manual_cells_accepts_solo(tmp_path):
    """單行小注钉成 kind=jiazhu_solo（sub 空）格式检查要放行（MJ 12-04 脉经 2:6:1 第 8 格「木」，此前只能借 jiazhu_a 的壳）。"""
    import json
    from open_guji_cv.feedback.lookup import check_manual_cells
    item = {"id": "b:6:1", "shard": "char-segmentation/manual-cells", "status": "active",
            "anchor": {"book": "b", "page": 6, "col": 1},
            "expected": {"cells": [
                {"slot": 1, "kind": "char", "y0": 0, "y1": 40, "x0": 0, "x1": 100},
                {"slot": 2, "sub": None, "kind": "jiazhu_solo", "y0": 40, "y1": 80, "x0": 50, "x1": 100}]}}
    p = tmp_path / "items.jsonl"
    p.write_text(json.dumps(item) + "\n", encoding="utf-8")
    assert check_manual_cells(p) == []


def test_nogeom_refuse_when_page_has_no_geom_at_all():
    """整页钉都没 geom（`_page_manual_geom` 返回 {}，殿本、史記 p2 的典型情形）也要拒，不能因为 geoms 为空就绕过。"""
    import pytest
    from open_guji_cv.steps.row_segment import ManualPinNoGeom
    gate, wins = _env()
    pc = PageCells(page=5, period=100.0, ref_w=200.0, columns=[_col(1), _col(2)])
    spec = [{"slot": 1, "sub": None, "kind": "char", "y0": 0, "y1": 60, "x0": 10, "x1": 90}]
    with pytest.raises(ManualPinNoGeom) as e:
        _apply_manual_cells(pc, {2: spec}, gate, wins, geoms={}, nogeom="refuse", book="01")
    assert "01:5:2" in str(e.value)
    out = _apply_manual_cells(pc, {2: spec}, gate, wins, geoms={}, nogeom="allow", book="01")
    assert out.columns[1] is not pc.columns[1]


def test_manual_fit_crop_ex_ink_box_is_inside_padded_crop():
    """产物 bbox 取墨框（不含 padding）：墨框在外扩裁块之内，且不越出人钉框＋跨框笔画。"""
    import numpy as np
    from open_guji_cv.steps.cell_shrink import _manual_fit_crop_ex
    img = np.full((120, 120), 255, np.uint8)
    img[40:60, 40:60] = 0
    img[100:110, :] = 0                      # 钉框外的黑带（版框）
    (x0, y0, x1, y1), p, iw, ih, (ix0, iy0, ix1, iy1) = _manual_fit_crop_ex(img, (30, 30, 80, 98), 0.1)
    assert (ix0, iy0, ix1, iy1) == (40, 40, 60, 60)
    assert x0 < ix0 and y0 < iy0 and x1 > ix1 and y1 > iy1 and (iw, ih) == (20.0, 20.0)


def test_manual_cells_history_without_ts_still_loads(tmp_path, capsys):
    """GUJI-792（三国志 11:34:5）：history 一条缺 ts 不能让整行作废、钉子失效；格式检查仍把它报成问题。"""
    import json
    from open_guji_cv.feedback.lookup import _manual_items_lenient, check_manual_cells
    item = {"id": "b:5:1", "shard": "char-segmentation/manual-cells", "status": "active",
            "anchor": {"book": "b", "page": 5, "col": 1},
            "expected": {"cells": [{"slot": 1, "kind": "char", "y0": 0, "y1": 40, "x0": 0, "x1": 100}]},
            "history": [{"ts": "2026-12-11T00:00:00Z", "change": "created", "why": ""},
                        {"change": "moved", "why": "列号 6→5"}]}
    p = tmp_path / "items.jsonl"
    p.write_text(json.dumps(item) + "\n", encoding="utf-8")
    assert len(_manual_items_lenient(p)) == 1
    assert "格式不对" not in capsys.readouterr().err
    assert any("history[1] 缺" in s and "ts" in s for s in check_manual_cells(p))

"""出口闸字框外来墨自检（gates/cell_foreign）：自造图，量邻字笔画伸进框、框线压进框、干净字三种。"""
import numpy as np

from open_guji_cv.gates.cell_foreign import foreign_ink, page_threshold, to_tl


def _page(tail=False):
    g = np.full((400, 200), 255, np.uint8)
    g[50:100, 80:120] = 0                # 字 1
    if tail:
        g[100:160, 100:104] = 0          # 字 1 的长笔伸进字 2 的框
    g[150:210, 70:130] = np.where(np.arange(60)[:, None] % 12 < 4, 0, 255)   # 字 2：几道横
    return g


BOXES = [(80, 50, 120, 100), (70, 150, 130, 210)]


def test_clean_box_no_foreign():
    f = foreign_ink(_page(), BOXES[1], BOXES, 1, 100.0)
    assert f["nb"] == 0 and f["out"] == 0 and f["hl_rows"] == 0


def test_neighbor_stroke_in_box():
    f = foreign_ink(_page(tail=True), BOXES[1], BOXES, 1, 100.0)
    assert f["nb"] > 0.03 and f["out"] == 0


def test_frame_line_rows():
    g = np.full((300, 300), 255, np.uint8)
    g[100:160, 140:150] = 0       # 字
    g[160:166, 20:280] = 0        # 横框线，穿出框两边
    box = (130, 100, 160, 166)
    f = foreign_ink(g, box, [box], 0, 80.0)
    assert f["hl_rows"] >= 3 and f["hline"] >= 0.6


def test_threshold_and_coords():
    assert page_threshold(np.array([[0, 255], [255, 0]], np.uint8)) == 128
    assert to_tl((10, 5, 20, 15), 100) == (79, 5, 90, 16)


def test_cells_foreign_dump_omitted_when_empty():
    """按格列表空时不落盘（row_segment_gate 与 foreign_ink 关时产物不变）；有格时按格可读。"""
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign, RowSegmentGateColumn
    c = RowSegmentGateColumn(col=3, admitted=True)
    assert "cells_foreign" not in c.model_dump(mode="json")
    c.cells_foreign = [CellForeign(slot=5, sub="a", nb=0.2, out=0.0, hl_rows=0, hits=["cell_foreign_ink"])]
    d = c.model_dump(mode="json")
    assert d["cells_foreign"][0]["slot"] == 5 and d["cells_foreign"][0]["hits"] == ["cell_foreign_ink"]
    assert RowSegmentGateColumn.model_validate(d).cells_foreign[0].nb == 0.2


def test_hold_dump_and_param_default():
    """高置信拦截档：hold=False 不落盘；foreign_hold_nb 缺省值不进参数 dump，改了才进，关 foreign_ink 时一起拿掉。"""
    from open_guji_cv.gates.cut_gate import CutGateParams
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign
    assert "hold" not in CellForeign(slot=1, nb=0.2, out=0.0, hl_rows=0).model_dump(mode="json")
    assert CellForeign(slot=1, nb=0.35, out=0.0, hl_rows=0, hold=True).model_dump(mode="json")["hold"] is True
    assert "foreign_hold_nb" not in CutGateParams().model_dump()
    assert CutGateParams().foreign_hold_nb == 0.0                                  # 12-01 起缺省关
    assert CutGateParams(foreign_hold_nb=0.3).model_dump()["foreign_hold_nb"] == 0.3
    assert "foreign_hold_nb" not in CutGateParams(foreign_ink=False, foreign_hold_nb=0.3).model_dump()


def test_foreign_hold_pass_demotes_admitted_not_human():
    """定字收尾字框外来墨闸：hold 的格降回待审（doubt seg_defect、seg_kind bleed），人裁格不动，没 hold 的不动。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_cell_state import _foreign_hold_pass
    a = NS(id="b:1:1:1", char="甲", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])
    h = NS(id="b:1:1:2", char="乙", admit=True, channel="human", provenance="human", evidence={}, doubts=[])
    c = NS(id="b:1:1:3", char="丙", admit=True, channel="lib", provenance="match", evidence={}, doubts=[])
    out = [NS(chars=[a, h, c])]
    holds = {a.id: {"nb": 0.35, "out": 0.0, "hl_rows": 0}, h.id: {"nb": 0.5, "out": 0.0, "hl_rows": 0}}
    ctx = NS(log=lambda s: None)
    assert _foreign_hold_pass(ctx, 1, out, holds) == 1
    assert not a.admit and a.doubts == ["seg_defect"] and a.evidence["seg_kind"] == "bleed"
    assert a.evidence["demoted_from"]["by"] == "foreign_hold"
    assert h.admit and c.admit and not c.doubts
    assert _foreign_hold_pass(ctx, 1, out, {}) == 0


def test_own_h_flat_box_not_held():
    """扁字被撑高的框：框上半是上一字的末笔（伸进来、大半在框外），本字只一横 → own_h 小；
    cut_gate 的 hold 判据另要 own_h ≥ foreign_hold_min_own_h。"""
    import numpy as np
    from open_guji_cv.gates.cell_foreign import foreign_ink
    from open_guji_cv.gates.cut_gate import CutGateParams
    g = np.full((300, 120), 255, np.uint8)
    g[20:110, 50:58] = 0            # 上一字的竖笔，伸进本框上部
    g[180:188, 20:100] = 0          # 本字：一横
    boxes = [(20, 10, 100, 100), (20, 95, 100, 190)]
    f = foreign_ink(g, boxes[1], boxes, 1, 90.0)
    assert f["nb"] > 0.1 and f["own_h"] < 0.2
    p = CutGateParams()
    assert p.foreign_hold_min_own_h == 0.45 and "foreign_hold_min_own_h" not in p.model_dump()
    assert CutGateParams(foreign_hold_min_own_h=0).model_dump()["foreign_hold_min_own_h"] == 0


def test_blob_foreign_counts_only_ink_taken_from_neighbour():
    """按字块归属量：上字的尾巴被分进下字字块才算；两字块干净时为 0（哪怕矩形互相套进）。"""
    from open_guji_cv.gates.cell_foreign import blob_foreign
    col = np.full((200, 60), 255, np.uint8)
    col[10:80, 10:50] = 0                 # 上字
    col[80:100, 40:46] = 0                # 上字的尾巴，伸到线（y=90）下面
    col[110:190, 10:50] = 0               # 下字
    up, dn = col[0:90].copy(), col[90:200].copy()
    clean_up = col[0:100].copy()          # 折线贴块后：尾巴整条在上字字块里
    clean_dn = dn.copy()
    clean_dn[0:10, 40:46] = 255
    a = blob_foreign(col, [((0, 0), up), ((0, 90), dn)])
    assert a[0] == 0.0 and 0.0 < a[1] < 0.05          # 60px 尾巴÷下字墨
    assert blob_foreign(col, [((0, 0), clean_up), ((0, 90), clean_dn)]) == [0.0, 0.0]


def test_foreign_blob_param_and_field_omitted_when_off():
    from open_guji_cv.gates.cut_gate import CutGateParams
    from open_guji_cv.products.kinds.row_segment_gate import CellForeign
    assert "foreign_blob" not in CutGateParams().model_dump()
    assert CutGateParams(foreign_blob=True).model_dump()["foreign_blob"] is True
    assert "foreign_blob" not in CutGateParams(foreign_blob=True, foreign_ink=False).model_dump()
    assert "nb_blob" not in CellForeign(slot=1, nb=0.2, out=0.0, hl_rows=0).model_dump(mode="json")
    assert CellForeign(slot=1, nb=0.0, out=0.0, hl_rows=0, nb_blob=0.12, hits=["cell_foreign_blob"]).model_dump(mode="json")["nb_blob"] == 0.12
